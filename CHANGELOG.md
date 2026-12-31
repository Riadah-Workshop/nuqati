# Changelog

All notable changes to Nuqati. Format follows [Keep a Changelog](https://keepachangelog.com/).
Notes written before this file existed are in [`docs/history/`](docs/history/README.md).

## [Unreleased]

### Added: journey management, step 1: request, risk assessment and approval (31 December 2026)

The owner: "Start the development, and do not forget the risk assessment and the approvals, like the MiX system."

- **New dashboard page "Journeys"** (Safety group, after Driving Hours; custom roles get it as a page of its own). Off for every
  company until its company admin switches it on in the page's Rules.
- **Request:** a manager plans a journey: vehicle, driver, from, to, departure and arrival, road, weather, load, passengers, mobile
  coverage, purpose. "Check the risk" shows what the journey would get before it is asked for.
- **Checks before it can be asked for:** never allowed: a driver who is inactive or a passenger, a vehicle that is not Active, a
  driver or a vehicle with another open journey at that time. Chosen per company (block, warn or off): expired documents (block),
  overdue service (warn), longer than the class's daily driving limit (warn). A driver who is not the one linked to the vehicle is
  always a warning.
- **Risk assessment:** 16 factors in three groups (driver, journey, vehicle and load), each with points the company can change or
  switch off: low safety score (last 28 days), documents expiring soon, long and very long drive (the company's driving-hours
  values for the vehicle class), night and the small hours, unpaved and off-road, no coverage, bad weather, alone in a remote
  area, truck or bus, hazardous or oversize load, passengers. The total gives the level: low, medium (20) or high (45).
- **Approval by level:** each level has a route: approved automatically, one manager, the company admin, or a manager and then the
  company admin. A new company starts with low automatic, medium one manager, high two steps. Nobody approves his own request
  (the company can allow it) and the two steps are two people. A rejection and a cancellation need a written reason.
- **States:** waiting for approval, approved, rejected, cancelled, in progress, completed. In this step a manager starts and
  completes the journey; starting and closing it from the vehicle's tracker, late alerts and escalation are the next step.
- The assessment is kept with the journey as it was when asked for; changing the rules later does not change it. Nothing here
  changes a driver's score.
- Server: `backend/app/journey_logic.py`, `backend/app/features/journeys.py` (`/api/v1/fleet/journeys...`). Dashboard:
  `web/src/Journeys.tsx`, `journeysUi.ts`, `journeys.css`.
- Database (revision 0049): `journeys`, `journey_approvals`; both are in the change log. Settings in `app_settings`
  (`journeys:<company>`). Every request, decision, cancellation, start and completion is in the security audit.
- Tests: `backend/test_journey_logic.py`, `backend/test_journeys_postgres.py` (live, in the CI list), `web/tests/journeys.test.ts`.
- Not in this step: asking from the driver's app, notifications to approvers, route corridor and check-ins, the tracker link.

### Added: where to download the driver app, on the sign-in page and the support pages (24 December 2026)

The owner: "Add the Apple iOS application as a scan (QR) and a link to download Nuqati, and a link for Google Play too."

- **Dashboard sign-in page:** a "Driver app" block under the legal links: a QR code that opens Nuqati Driver on the App Store, the
  App Store link, and a Google Play line (`web/src/AppDownload.tsx`, `appStores.ts`).
- **Google Play says "Coming soon"**, not a link: the app is still in the closed test and has no public page (a link would open
  "not found"). When Google grants production access, put the address in `PLAY_STORE_URL` in `web/src/appStores.ts`.
- **Support pages** (`/support/`): a "Get the app" section with the App Store link.
- Plain links, no store badge artwork (standing decision). Checked in headless Chrome at phone width, Arabic and English.
- Tests: `web/tests/appStores.test.ts`.

### Changed: the road-entry reminder speaks the owner's own Arabic words, and a sharp turn has its own sentence (24 December 2026)

The owner, by voice: "دخلت شارع 80 خفف السرعة. أمامك منعطف خطير هدئ السرعة إلى 40. أمامك منعطف هدئ السرعة إلى 60. Add them to the
server so the app uses them."

- **Arabic words changed on the server** (`in_vehicle_alerts_logic.py`), so phones with the app that has the reminder (#281) say
  them after the server is deployed, with no new release:
  - a slower road: «دخلت شارع سرعته {limit}، خفّف السرعة.»
  - a turn: «أمامك منعطف، هدّئ السرعة إلى {limit}.»
- **New: a sharp turn**, a turn whose limit is 40 or less (the loops): «أمامك منعطف خطير، هدّئ السرعة إلى {limit}.» English and Urdu
  too. The server sends `sharp_turn_words` and `sharp_turn_max_kmh`; the Android and iPhone recorders choose them. **This part
  needs a new app release**; an older app says the turn's sentence for a sharp turn.
- English and Urdu sentences for the road and the turn are unchanged. The voice is still the phone's own.
- The reminder still sounds on entering the turn (the limit read 3 seconds in a row), not before it: "ahead" is the owner's wording.
- Not tried on a real phone. Tests: `test_in_vehicle_alerts_logic.py`, `test_in_vehicle_alerts_app_contract.py`, `web/tests/inVehicleAlerts.test.ts`.
### Removed: the Low Power Mode notice on iPhone (24 December 2026)

The owner: "It turned out that Low Power Mode does not affect the trips, so I want it removed from the app, the notice entirely."

- **iPhone:** no orange banner, no prompt (it came back every ten minutes) and no notification from the recorder when Low Power
  Mode is on. `refreshPowerSave` never reports it on an iPhone; the recorder no longer listens for the change.
- **Android is unchanged:** the Battery Saver banner and its one-time dialog stay (Battery Saver was not what the owner tested).
- The support pages no longer tell drivers to switch Low Power Mode off.
- Needs a new app release. Not measured: whether messages and uploads arrive later on an iPhone with Low Power Mode on.
- Tests: `test_driver_ios_fixes_contract.py`, `test_driver_android_matches_ios_contract.py`, `test_ios_foreground_notifications_contract.py`.

### Added: the Al-Riadah Solutions emblem is drawn into the driver app (23 December 2026)

The owner asked for the Solutions logo to be part of the app's graphics with no edges around it, drawn and not a picture, and
behind the pages the way al-riadah.sa shows it.

- **Drawn by code, not a picture.** `NuqatiSolutionsEmblem` (`driver_app/nuqati_adaptive.dart`) draws the winged piston from
  paths, as `NuqatiMark` draws the Nuqati mark: no box, no edge, sharp at any size. One wing was traced from the emblem on the
  website (`assets/img/logo-emblem.png`, 300 x 115) and is mirrored for the other; the piston is drawn from plain shapes. The
  same paths are kept as `ops/brand/solutions-emblem.svg`.
- **Behind every page.** `NuqatiSolutionsBackdrop` puts the emblem in one colour (the app's lime at 8 %) behind the sign-in
  page and the signed-in pages, wider than the screen so the wing tips run off both sides. It takes no touches and is not
  read out by the screen reader.
- **On the sign-in page** the emblem in its own colours stands above "By Al-Riadah Workshop".
- A company's own logo, when it has one, is unchanged. The manager app and the dashboard are unchanged.
- Tests: `driver_app/test/nuqati_mark_test.dart` (+3: nothing is drawn around the emblem, the one-colour form has no outline,
  the background takes no touches and fits five screen sizes). Not yet seen on a real phone.
### Changed: where the road's limit is known, the general speed does not apply (23 December 2026)

- **The owner's request:** "If the road is 110 and the limit I set is 100, ignore mine. If the road's speed is there, the driver
  is judged by the road's speed; if it is not clear or cannot be found, the general speed applies." Before, a driver at 105 on a
  110 road was warned and counted by the general 100.
- **When:** only for a company with "Speeding by road limit" **On**. On Trial the road's rule counts nothing, so the general
  speed still applies everywhere; Off is unchanged.
- **Phone:** while the app knows the road's limit, the recorder's general speed rule is silent: no event, no notification, no
  buzzer or voice. The road's rule (its limit plus the company's margin, for its hold time) warns and counts instead. When the
  road cannot be told (a poor fix, beside a main road without a match, the roads not on the phone yet), the general speed applies
  again, at most 15 seconds later.
- **Server:** a general-rule speeding event sent by a phone (an older app too) is acknowledged and not recorded where the road's
  limit is known at that point (`ROAD_LIMIT_APPLIES`); the road's rule judges that stretch when the trip is checked. Where the
  road cannot be told, the event is recorded as before.
- **Roads that are not on the map** (the owner, 23 December 2026): no longer a 30 street. A point with no matching road within
  30 m has no road limit, on the server and on the phone, so the company's general speed applies there, in Trial and On alike.
  On the Road Speed page those kilometres now count as "unknown" instead of "street". Phones with the older app keep warning at
  30 there until they update; the server no longer counts it.
- The phone part needs a new app release and was not tried on a real phone; the server part works with the apps in use now.

### Added: a spoken reminder on entering a slower road or a turn (23 December 2026)

- **The owner's request:** "I was on a 110 road and entered an 80 road: please slow down, the speed on this road is 80. A turn:
  please slow down to 60." Optional, chosen on the dashboard.
- **Dashboard:** Configuration > Event rules > In-vehicle alerts has a new line, **Entering a slower road or a turn**, with the
  same choices as the others (Off, Buzzer, Voice, Buzzer + voice) at the company, a class, a group or one vehicle. Off unless
  chosen. It sounds at once (delay 0 unless changed) and once.
- **Phone:** the driver is on a new road once its limit has been read for 3 seconds in a row (a GPS jump to the road beside him
  says nothing). He hears the reminder when the new limit is lower than the road he was on and he is still faster than it; one
  who has already slowed down, or who enters a faster road, hears nothing. At most one reminder in 15 seconds. A turn (a ramp or
  a loop of a yellow road) has its own sentence. English, Arabic and Urdu, with the road's number spoken.
- It is a reminder, not a violation: no event, no score. It needs "Speeding by road limit" on Trial or On, which is what puts
  the roads' limits on the phone, and a new app release. Not yet tried on a real phone.

### Added: a tracker's whole record, its inputs, and the panic button (22 December 2026)

- **Everything the tracker sends is shown.** Vehicles > GPS hardware devices > a tracker > **Parameters and inputs**: a table cut
  into groups (position, power and battery, inputs and outputs, status, network, counters, driving and alarms, other), each
  parameter with its value and when it was last sent. Teltonika's parameters are named (`app/tracker_params.py`); one that is
  not known is shown by its number. `GET /api/v1/hardware/devices/{id}/parameters`.
- **Which input is the ignition, which is the panic button**, per device (`PUT /api/v1/hardware/devices/{id}/inputs`). Ignition:
  automatic, the tracker's own ignition signal, an input, the vehicle's voltage, or movement. Panic button: automatic, none, or
  an input. The owner's default: the first input is the ignition and the next one is the panic button (inputs 0 and 1 on a
  tracker that counts from 0, inputs 1 and 2 on one that counts from 1); a make with an ignition signal of its own (Teltonika)
  uses that signal while the setting is automatic. Changing the ignition reads the stored records of the last 30 days again and
  makes the vehicle's trips again.
- **Check the ignition from the data** (`POST /api/v1/hardware/devices/{id}/detect-ignition`): looks at the stored records of
  the last 14 days and says which signal follows the driving (on in at least 95 % of the records taken above 5 km/h, and also
  seen off), with the figures for each candidate, and can fix it as the device's ignition. With fewer than 20 records of
  driving it says so and chooses nothing.
- **Panic button.** The input going from off to on raises one SOS alert for the vehicle (SOS alerts page, e-mail to the
  company's managers), with the driver linked to the vehicle, or none. Held, or pressed again within 10 minutes while the alert
  is open: no second alert. A press found in records more than 30 minutes old raises nothing.
- **Historical Tracking** lists the tracker's inputs and outputs that changed during a vehicle's trip, with the time; choosing
  one moves the map to it.
- Database (revision 0048): `telematics_devices.ignition_source`, `panic_input`, `panic_on`; `sos_alerts.source`, and
  `sos_alerts.driver_id` may be empty. The change log no longer records an update that only moved a device's bookkeeping
  (`last_seen_at`, `trip_cursor_at`, `panic_on`): the receiver wrote two rows to the log with every batch of records.
- Not in this change: other makes of tracker (Ruptela, Meitrack and others), marks for input changes on the map, driving
  events and a score for the vehicle from the tracker.
- Tests: `backend/test_tracker_params.py`, `backend/test_tracker_inputs_postgres.py`, `web/tests/trackerParams.test.ts`.

### Changed: the terms of use are completed, no longer a draft (22 December 2026)

The owner asked to fill what was missing on `/terms/ar/` and sent the commercial registration certificate.

- **Operator:** ورشة حلول الريادة لصيانة السيارات, an establishment (مؤسسة), commercial registration / unified national number
  7041250908 (from the certificate, issued 6 August 2024). The English name is a translation; the certificate is Arabic only.
- **Effective date:** 22 December 2026. **Contact:** Al Khobar and `privacy@al-riadah.sa` (the only published address; no street
  address or phone was given).
- **Chosen by Claude because the owner left the question unanswered, to confirm with counsel:** fees "as set in the company's
  agreement or on the Subscription page" with VAT on top and the pause the billing engine really applies; liability cap = fees
  paid in the 12 months before the claim; Saudi law; the competent courts in Al Khobar after 30 days of amicable settlement.
- The draft banner and the highlights are gone and the pages are `index,follow`. English and Arabic say the same.
- Not done: the App Store listing still has no terms address; no lawyer has read the text.
- Test: `backend/test_terms_pages_contract.py`.

### Added: the App Store listing of Nuqati Driver, filled in by a workflow (22 December 2026)

The owner: "arrange to publish the iOS app, filling all details"; he chose a public App Store listing and the automatic way.

- **The listing is a folder:** `ops/ios/store_listing/driver/`: name, subtitle, keywords, promotional text and description in
  English and Arabic, the category (Business, then Navigation), the privacy and support addresses, the copyright line and the
  notes for App Review. The texts do not name Android or Google Wallet (App Review refuses that in App Store texts).
- **Workflow "App Store listing (check, fill in)"** (`ops/ios/app_store_listing.py`, the Apple API key the TestFlight release
  already uses): `check` prints what is on the listing and what would change; `apply` sends it, sets "release by hand after
  approval" and chooses the newest processed TestFlight build. It never submits for review.
- **The reviewer's contact and the demo account are GitHub secrets** (`APP_REVIEW_CONTACT`, `APP_REVIEW_DEMO_USER`,
  `APP_REVIEW_DEMO_PASSWORD`), never files: the repository is public. They are never printed. Without them everything else is
  sent and the run names what is missing.
- **Help and support pages** at `/support/` (English and Arabic), because Apple requires a support address: signing in, trips not
  recorded, alerts, whom to contact. The contact on them is the privacy address until a support address is given.
- **Age rating:** "Shared Location: Yes" (Apple's descriptor since 16 November 2026); `docs/STORE-LISTING.md` section 6.1 no longer
  says "None to everything".
- **Still by hand** (no API, or the owner's decision): App Privacy, age rating, price and countries, screenshots, submitting.
  The order of the steps: `docs/STORE-LISTING.md` section 8.
- Not verified against Apple: the calls follow Apple's documentation and are tested against a stand-in; the first run is the
  first real test. Caddy was not run here (CI parses the file). Tests: `backend/test_app_store_listing.py`,
  `backend/test_support_pages_contract.py`.

### Changed: "My documents" is now "My digital documents", shorter and better looking (21 December 2026)

The owner: "make My documents more beautiful, shorter and impressive", and "name it وثائقي الرقمية".

- **The name** is "My digital documents" / «وثائقي الرقمية» / «میری ڈیجیٹل دستاویزات»: the page, the tile in Settings, the tour
  step, the reminder on Home, the reminder and "scan again" messages the server sends, and the company switch on the dashboard.
- **A summary opens the page:** a ring of how many documents are valid ("5/5"), one line ("All valid", "2 need renewing",
  "3 to add") and the counts that are not zero.
- **Each document is one short card:** a picture of its kind, its name, a coloured state pill (Valid, Expiring, Expired, Not
  added, No date yet), then its number, its expiry day and the time left ("5 years left", "13 days left", "7 days ago") as
  small facts. The state's colour runs down the card's edge.
- **Less text.** The sentence that was on every card ("Scanned. You can scan it again when it is about to expire, or when your
  manager asks.") is a small "Scanned" mark, and the rule is said once at the foot of the page. "Number:" and "Expiry:" are
  icons. On an iPhone 14 the page showed two and a half documents; it now shows the five almost whole.
- Nothing else changed: the same documents, the same scan rules, the same server answers. App side only, apart from the name in
  the server's messages and on the dashboard. Needs a new app release.
- Not tried on a phone. Tests: `driver_app/test/driving_board_test.dart` (the summary, the cards, the time left in three
  languages, a narrow screen with a large font), `backend/test_driver_documents_cleaning_contract.py`.

### Added: emergency numbers in the driver app, and a switch for the company (21 December 2026)

The owner: "add the emergency numbers in Saudi Arabia to the driver app for quick access", and "optional in the app in case
it is not wanted".

- **A red button in the title bar** of the driver app, on every page of a signed-in driver and on the passenger's page, opens
  a sheet with the country's numbers: 911 (unified emergency, in the regions it covers), 999 police, 997 ambulance, 998 Civil
  Defence, 993 traffic, 996 Road Security and 920000560 Najm, each with one line saying when to call it. English, Arabic and Urdu.
- **A press opens the phone's dialer** with the number filled in; the driver presses call himself. The app has no permission
  to place calls.
- **The numbers are inside the app**, so they are there with no internet. They follow the company's country, which
  `GET /api/v1/mobile/me` now sends (`country`); only Saudi Arabia has a list, and a company of another country has no button
  until that country's numbers are added.
- **The office** is the first line when the app knows its number: the passenger's office, or for a driver the workshop manager's
  contact while "Request workshop help" is on.
- **Calling for help is not phone use:** for ten minutes after an emergency number was dialed from the app, no phone-use event is
  counted or sounded. The office's number does not start this.
- **A tenth company switch, "Emergency numbers"** (`emergency_numbers`), on until it is turned off. A phone follows within
  about two minutes.
- **The company's own admin controls it:** Configuration > In-vehicle alerts has a panel "Driver app: your choices" with this one
  switch, saved at each press. The server lets a company admin change `emergency_numbers` of his own company and nothing else
  (`COMPANY_ADMIN_KEYS`); the other nine switches and the score period stay with the Super Admin, who also has this one in the
  company's "Driver app features". Each change is audited as `company.app_features_update` with who made it.
- Needs a new app release (Android and TestFlight); the server and dashboard part works with the installed app, which ignores it.
- Not tried on a phone. Tests: `backend/test_driver_emergency_numbers_contract.py`, `backend/test_company_features_postgres.py`
  (live: the company admin's switch, what is refused, what the phone is told), `driver_app/test/driver_help_test.dart`
  (the list, the country, the ten minutes, the sheet on four screens x four font sizes x three languages).

### Changed: reports show vehicles and drivers apart; RAG for the vehicle and for the driver (21 December 2026)

- **Monthly report.** Each vehicle is reported from its own record (`app/vehicle_record.py`): its tracker's trips, else its
  dashcam's, else the phone trips driven in it. The vehicles list gains **Source**, hours, a score and RAG, and a new export
  **Monthly RAG score: vehicles** (`kind=vehicle_rag`) sits beside the drivers' one. Drivers are reported from their own phones,
  as before, whatever their vehicle has. For a company with no tracker and no dashcam the vehicle figures are unchanged.
- **Flexible RAG report.** "Report on": **Drivers (from their phones)** or **Vehicles (from their own record)**
  (`GET /api/v1/fleet/flexible-rag/reports?subject=vehicle`), in the daily, summary and year-to-date views, with CSV.
- **What a vehicle's score is.** The score of the phone trips driven in it. Kilometres a tracker or a dashcam recorded carry no
  events yet, so they are listed as **not scored** and the vehicle shows no RAG for them, instead of a score that leaves them
  out. Reading the devices' own events (speeding, harsh braking) is the next step.
- Not changed: the four report-suite reports (movement, daily trips, utilization, daily RAG) still read the phone trips.
- Tests: `backend/test_vehicle_reports_postgres.py`, `web/tests/vehicleReports.test.ts`.

### Added: dashcams linked to the vehicle, Video Gallery and Live Video (21 December 2026)

The owner's decisions: all the common dashcam families are to be supported; the gallery holds event clips and any time a
manager asks the camera for; road and cabin cameras are both shown; a video is kept 15 days.

- **The source of a vehicle's record is now: its tracker, else its dashcam, else its driver's phone.** A dashcam with its own
  SIM and GPS is linked to the vehicle like a tracker (`telematics_devices.kind = 'dashcam'`, with its cameras). Without a
  tracker its positions make the vehicle's trips and kilometres by the same rules as a tracker's; beside a tracker it gives
  video only (`app/tracker_trips.py`). The driver's record, trips and score stay with his app in every case.
- **Vehicles > GPS hardware devices** links a dashcam: brand (Jimi, Howen, Streamax, or another JT/T 808 and 1078 camera), model,
  device number and cameras (road, cabin). One dashcam per vehicle.
- **Video Gallery** (Fleet menu): the videos of a vehicle. Event clips arrive from the camera by themselves; **Ask the camera for a
  time** asks it for 10 to 180 seconds of any moment of the last 30 days, and the video appears when the camera has sent it (a
  camera that is not connected is asked when it connects, for up to a day). Road and cabin of the same moment are one card.
  Play, download, delete. A video is deleted 15 days after it arrived.
- **Live Video** (Fleet menu): watch the road or the cabin camera now. A viewing ends by itself after 5 minutes, when the page
  is closed, or on Stop; a camera that does not answer in a minute ends the request. Refused while the driver has Privacy Mode
  on. Nothing is recorded from the page.
- **Who and what is written down.** The two pages are for Super Admin, company admin and fleet manager only, and are two new
  pages in custom roles. Every viewing, request, deletion and live session is in the security audit (`video.view`,
  `video.request`, `video.delete`, `live_video.start`, `live_video.stop`, `retention.video_purge`).
- **Files.** Videos are files on the new `nuqati_videos` volume (`NUQATI_VIDEO_DIR`, default `/data/videos`), never in the
  database and never served by a public link: the page fetches a file with the person's token and plays it from memory. The
  live picture is a fragmented MP4 the API passes on as it is written, played by the browser's own player. The dashboard's
  Content-Security-Policy now allows media from memory (`media-src 'self' blob:`); without it the browser refuses to play.
- Database: revision 0047 (`telematics_devices.kind`, `telematics_devices.cameras`, tables `vehicle_videos`,
  `live_video_sessions`; both tables are left out of the change log).
- **Not in this change: the camera services.** Each family of cameras speaks its own protocol (JT/T 808 and 1078 for Howen,
  Streamax and most others; Jimi's own protocol; Teltonika DualCam through a Teltonika tracker). The program that speaks it
  ("camera service") delivers positions, clips and the live picture through `app/dashcam_videos.py` ("For a camera service").
  None is included yet, so until the first one is connected a request waits and live video ends unanswered. Also not in this
  change: a vehicle score from the tracker or the dashcam, and the vehicle and driver RAG reports.
- Tests: `backend/test_dashcam_videos_logic.py`, `backend/test_dashcam_videos_postgres.py`, `web/tests/video.test.ts`,
  `backend/test_web_csp.py`.

### Added: the vehicle's own trips, live position and mileage from its tracker (21 December 2026)

Vehicles and drivers are now two records. A vehicle with a tracker takes everything from the tracker; a vehicle without one
takes it from its driver's phone, as before; the driver's record and scores stay with his app.

- **Trips from the ignition wire.** A trip starts when the tracker reports ignition on and ends when it reports ignition off
  (`app/tracker_trips_logic.py`). A tracker that goes quiet for 30 minutes has its trip ended at its last record. A key turned
  and back (under 100 m and under 5 minutes) is not a trip. If the ignition wire is not connected (the tracker
  reports ignition off, or nothing, while the vehicle moves), movement stands in for it: the trip starts above 5 km/h or when
  the tracker's accelerometer reports movement (IO 240) and ends after 5 minutes standing; such a trip is kept only when the
  vehicle went 100 m or more. Distance is the tracker's own odometer (IO 16) when it sends one, otherwise measured between the records.
- **Records in any order.** Records that arrive late or newest first make the trips again from that point, so the trips and the
  kilometres are the same in whatever order the tracker sends them (`app/tracker_trips.py`).
- **Mileage.** Each tracker trip adds its kilometres to the vehicle once (odometer reading of source `GPS_TRACKER`). While the
  tracker is the vehicle's source (it reported in the last 24 hours), the phone trips of that vehicle add nothing.
- **Live Tracking** shows a vehicle with a tracker where its tracker is, under the same plate, with the ignition state. A parked
  tracker that reports only now and then is shown as parked, not as stale. The driver's Privacy Mode still hides the position.
- **Historical Tracking** has a **Vehicles** tab: the trips of the vehicles themselves, each with its source, and a button to open
  the day on the map. The day view and the Live Tracking panel read the vehicle's own trips
  (`GET /api/v1/fleet/vehicle-trips/search`, `GET /api/v1/fleet/vehicle-trips/{id}/route`). The **Trips** tab stays the drivers'.
- **Vehicles > GPS hardware devices** shows how many trips each tracker made and whether it reports the ignition wire, and has
  **Make trips again** (`POST /api/v1/hardware/devices/{id}/rebuild-trips`) for the stored records of the last 30 days.
- Database: table `vehicle_trips`, column `telematics_devices.trip_cursor_at` (revision 0046). `vehicle_trips` is left out of the
  change log, as `trips` is. The GPS clean-up also clears the start and end positions kept on old vehicle trips.
- Not in this change: events and a score for the vehicle from the tracker, tracker positions in "Who was here" and the
  violation map, geofence alerts from tracker positions.
- Tests: `backend/test_tracker_trips_logic.py`, `backend/test_tracker_trips_postgres.py`, `web/tests/vehicleTrips.test.ts`.

### Added: store listing draft for the driver and manager apps (docs only)

`docs/STORE-LISTING.md`: names, short and long descriptions in Arabic and English, App Store privacy label and Google Play Data
safety answers taken from what the apps send, review notes with demo logins to fill in, the Play declarations (background
location, foreground service, usage access), and the steps in App Store Connect and Play Console. Owner facts are [TO FILL].

### Added: draft impact assessment for location tracking (PDPL paperwork)

- `docs/compliance/LOCATION_IMPACT_ASSESSMENT.md`: what location is collected and when (trip points, events, position on request,
  assistance, SOS and crash check, passengers, trackers), who sees it, how long it is kept, what the driver is told, the driver's
  controls, necessity, risks and measures, sign-off. Written from the code with file references; facts only the owner or counsel
  can give are `[TO FILL]`.
- `docs/compliance/INCIDENT_RESPONSE.md`: the contact table has a `[TO FILL]` in every empty cell.
- Hosting provider and country and the mail provider stay to be filled in `docs/compliance/DATA_INVENTORY.md`.

### Added: terms of use page in English and Arabic (draft, facts to fill in)

- `/terms/en/` and `/terms/ar/` (`web/public/terms/`), in the style of the privacy policy and served by Caddy the same way; `/terms`
  opens the English page. The text follows what the product does (accounts made by the company, no sign-up, location and scores
  are estimates, crash check and SOS are not an emergency service, the company's responsibilities). Every fact only the owner
  knows (legal name, address, fees, liability cap, governing law, contact, effective date) is a highlighted `[TO FILL: ...]`,
  and the pages are `noindex` until those are filled.
- Linked from the privacy policy pages and, with the privacy policy, under the dashboard's sign-in form.
- Test: `backend/test_terms_pages_contract.py`.

### Added: GPS points can be deleted after a set number of days (off by default)

The privacy policy says records are deleted when no longer needed, but GPS history was kept forever. Rule R1 of
`docs/compliance/RETENTION_SCHEDULE.md` now has its clean-up job; it does nothing until the owner sets the number of days.

- **`NUQATI_GPS_RETENTION_DAYS`** (API service; empty or `0` = keep everything, the default): about every six hours the API deletes
  the GPS points and duplicate-guard receipts of trips that ended longer ago, a whole trip at a time, and tracker points recorded
  longer ago. Active trips, trip rows, driving events, odometer readings and scores' stored values stay. At least 120 days (the
  driver app may still upload an offline trip 90 days later); a value it cannot trust deletes nothing and is logged as
  `NUQATI_GPS_RETENTION_REFUSED`.
- **`NUQATI_GPS_RETENTION_DRY_RUN=1`** only counts. Each run that finds something is logged (`NUQATI_GPS_RETENTION`) and audited
  (`retention.gps_purge`, counts only, never a place).
- No migration. How to switch it on: `docs/compliance/RETENTION_SCHEDULE.md` section 3a.
- Tests: `backend/test_gps_retention_logic.py`, `backend/test_gps_retention_postgres.py` (live, in CI).

### Added: the driver app links the privacy policy and the terms of use on the website

Apple and Google expect an app to link its privacy policy. The driver app now has **Privacy policy · Terms of use** under the sign-in
form and at the bottom of the passenger page, and **Full privacy policy** and **Terms of use** rows in Settings (under the three short
in-app policies). They open the page in the phone's browser, on the server the app already uses (`NUQATI_API`), in Arabic for Arabic
and in English for English and Urdu (`/privacy-policy/{en,ar}/`, `/terms/{en,ar}/`; the terms pages come with pull request #230).
The manager app is not changed yet: it has no way to open a web page without adding a package.

### Changed: Nuqati is for client companies' staff only; administrators control every account

Asked for (2026-12-14): Khotwa and Nuqati are not public apps, only for people working in the client companies. There is still no
sign-up anywhere: an administrator creates every account, and these changes give administrators the rest of the control.

- **Taking access away signs the person out everywhere at once.** Deactivating a user (Users & Access, or the user editor), setting
  a driver to Inactive or Archived, or changing a driver's Iqama / ID number ends every session: dashboard tokens, the "keep me
  signed in" cookie and the driver's phone session. Switching the account back on later does not bring the old sessions back.
  The audit row says how many sessions ended.
- **Send password reset link** (Users & Access, row menu): emails the person a reset link without the administrator seeing or
  choosing a password. `POST /api/v1/users/{id}/send-password-reset`, at most one every 2 minutes, audited as
  `auth.password_reset_sent`. Needs the e-mail settings that "Forgot password" already uses.
- **Unlock sign-in** (Users & Access, row menu, and the driver editor): lifts the "too many attempts" block for that person.
  `POST /api/v1/users/{id}/unlock-sign-in` and `POST /api/v1/drivers/{id}/unlock-sign-in`, audited as `auth.sign_in_unlocked`.
- **A password an administrator chose must be replaced.** New accounts, accepted invitations aside, and passwords set by an
  administrator are marked `must_change_password` (migration `0030`). Sign-in and `/api/v1/auth/me` return the mark. On the
  dashboard the server answers everything else with 403 `password_change_required` until the person chooses their own password,
  and the web dashboard shows that form first. Drivers are not refused by the server: the driver app asks for a new password
  right after sign-in. The manager app has no change-password screen yet, so it shows the server's sentence.
- Company admins can send reset links and unlock their own company's managers, representatives and drivers (by the API; the
  Users & Access page is Super Admin only).
- Docs: docs/OPERATIONS.md section 10 (accounts) and the new section 20 (App Store Unlisted / Custom App, Google Play private app,
  review notes with a demo login); docs/IOS.md section 6.
- Tests: `backend/test_staff_only_accounts_contract.py`, `backend/test_staff_accounts_postgres.py` (live),
  `web/tests/accountHelp.test.ts`.

### Added: security emails, your own name and a stronger password rule on the dashboard

Asked for (2026-12-14): review the sign-in, password and account basics of every app against the standard of leading apps.

- **Security emails** (`backend/app/account_notices.py`), in English and Arabic, sent after the reply and never failing it:
  password changed (in My account or by reset link); sign-in email changed, sent to the **old** address with the new one
  masked; a dashboard sign-in (web or Nuqati Manager) from an address the account has not used in 90 days
  (`NUQATI_SIGN_IN_ALERTS=0` turns only this one off). They use the existing SMTP settings.
- **My account: your name.** `PATCH /api/v1/account/profile` (audited as `account.profile_changed`). A driver's name stays the
  company's record.
- **Password rule** (`backend/app/dashboard_password.py`, mirrored in `web/src/accountUi.ts`): 12 to 128 characters as before,
  and not the email name, not one or two characters repeated, not digits only, not a common word with numbers ("Password2026!").
  Applied to the change in My account, the reset link and the invitation. Changing the password is now rate limited.
- **Sign-in page:** show / hide password button; the invitation and recovery fields carry password-manager hints.
- Tests: `backend/test_account_notices_logic.py`, `backend/test_account_basics_contract.py`, `web/tests/account.test.ts`.

### Added: account basics in the two apps

Asked for (2026-12-14): sign-in, forgot password, change password and saving the sign-in on the phone, as in leading apps, in the
driver app and Nuqati Manager too. Neither app offers account deletion (owner's decision, 2026-12-14): accounts are created and
managed by the company, a Company Admin deactivates them, and erasure requests go to the company.

- **Driver app:** the Iqama and password fields are one autofill group (the phone's password manager offers and saves them);
  *Forgot password?* under Sign in says the company administrator resets it and hands over a temporary password.
  Change password fields carry autofill hints.
- **Nuqati Manager:** autofill on email and password; *Forgot password?* sends the same emailed one-time link as the dashboard;
  *My account* (app bar): name and email, *Change password* (signs out, as the server ends every session), *Sign out of all
  devices* (`POST /api/v1/auth/logout`). Arabic labels for all of it.
- docs/IOS.md: the account deletion answer for App Store review (not offered: no sign-up in the apps).
- Tests: `backend/test_apps_account_basics_contract.py`.

### Added: download my data

Asked for (2026-12-14): the basics leading apps have. Saudi PDPL gives a right of access. Account deletion is **not** offered (owner's
decision, 2026-12-14): accounts are created and managed by the company and drivers' trips and safety events are company safety and
audit records, so a Company Admin deactivates an account and erasure requests go to the company (docs/compliance/DATA_SUBJECT_REQUESTS.md
section 5).

- **Download my data** in My account: `GET /api/v1/account/export`, a JSON file (profile, driver record, a year of trips,
  90 days of sign-ins). Throttled and recorded as `account.data_exported`; refused while a Super Admin is signed in as someone.
- Docs: docs/compliance/DATA_SUBJECT_REQUESTS.md sections 3 and 5.
- Tests: `backend/test_account_export_logic.py`, `backend/test_account_export_contract.py`, `web/tests/myData.test.ts`.

### Changed: the wallet card says "Nuqati from Al-Riadah Workshop"

Asked for (2026-12-10): the card should mention the workshop, that Nuqati is from Al-Riadah Workshop.

- Front: a "From: Al-Riadah Workshop" field beside the model and awards ("من: ورشة الريادة" in Arabic).
- Back: the first line reads "Nuqati from Al-Riadah Workshop" ("نقاطي من ورشة الريادة").
- The card's organization is "Al-Riadah Workshop", so the lock-screen welcome near a workshop appears under that name.
- A driver gets the new wording when he presses "My card in Apple Wallet" again.
- Tests: `backend/test_wallet_card_logic.py`.

### Added: set up the Apple Wallet card from the dashboard (no Mac needed)

Asked for (2026-12-10): "I don't have Mac". The certificate steps needed a Mac or OpenSSL commands.

- **Dashboard, Companies (Super Admin): "Apple Wallet card".** Three steps: "Create signing request" saves a small file; at Apple
  that file becomes a Pass Type ID certificate; the `.cer` is uploaded in the same panel and the card switches on.
- The private key is made on the server and never leaves it (kept sealed with the server's secret). Only the request is handed out.
- Nothing is typed: the Pass Type ID and the team are read from Apple's certificate. A certificate made from another request, or
  one that is not a Pass Type ID certificate, is refused with what to do.
- Apple's intermediate certificate is fetched by the server from apple.com; if that fails the panel asks for the file.
- The panel shows where the setup stands, warns from 30 days before the certificate ends, and can switch the card off.
- Server: `GET` / `DELETE /api/v1/admin/wallet-card`, `POST .../request`, `PUT .../certificate` (Super Admin only, audited). A setup
  in the server settings (`NUQATI_WALLET_*`) still works and wins.
- **Not verified:** tried with a made-up certificate authority only; Apple's own certificate has not gone through it yet.
- Tests: `backend/test_wallet_card_logic.py`, `backend/test_wallet_card_postgres.py` (live), `web/tests/walletCard.test.ts`.

### Fixed: the wallet card's settings did not reach the API

`compose.yml` names every setting it hands to the API, and the `NUQATI_WALLET_*` settings were not in it, so setting them in
Coolify would have changed nothing. They are now passed through, listed in `.env.example`, and `docs/OPERATIONS.md` has the steps
to make the Pass Type ID certificate. A test keeps the three in step.

### Added: the score period on the widgets and the wallet card, per company

Asked for (2026-12-10): change weekly / monthly from the dashboard, "per company".

- **Dashboard, Companies (Super Admin):** the "Driver app features" panel of a company, and the list in "+ Add company", have
  "Score on the widgets and the wallet card": **Last 7 days** (the start) or **This month**.
- The iPhone and Android widgets and the wallet card follow: the number, the trips and distance beside it, and the words
  ("Last 7 days" / "This month").
- Server: `score_period` in `GET` / `PUT /api/v1/companies/{id}/app-features` (change: Super Admin, audited);
  `GET /api/v1/mobile/score-summary` scores the chosen period. Kept in `app_settings`; no database change.
- A phone shows the change the next time the app refreshes the widget (within ten minutes while open); the wallet card when the
  driver presses its button again.
- Tests: `backend/test_company_features_logic.py`, `backend/test_company_features_postgres.py` (live), `web/tests/companyFeatures.test.ts`.

### Added: the driver's card in Apple Wallet (server and iPhone app)

Asked for (2026-12-10), with a picture of a wallet card: a card with the driver's name and vehicle, his score, the service
reminders and awards, in the app's dark blue and green, that welcomes him near the workshop.

- **The card:** score for the last 7 days (top), the driver's name, the vehicle (plate, model, year), the most urgent service, the
  number of awards, and a QR code that identifies the driver and plate. On the back: every service reminder, the awards, the
  company and when it was updated. English or Arabic, by the app's language.
- **Near a workshop:** the company's Geofence Location zones of type "workshop" (up to ten) are put on the card; within about
  300 m the card comes to the lock screen with "Welcome to Al-Riadah workshop solution" (changeable on the server).
- **In the app (iPhone):** Settings, "My card in Apple Wallet". Apple's own sheet adds it; pressing again later replaces the card
  with fresh numbers. Nothing is added without the driver pressing Add.
- **Server:** `GET /api/v1/mobile/wallet/card` makes and signs the card (`backend/app/wallet_card_logic.py`).
- **Off until set up:** Apple requires a "Pass Type ID" certificate. Until `NUQATI_WALLET_PASS_TYPE_ID`,
  `NUQATI_WALLET_TEAM_ID`, `NUQATI_WALLET_CERT_P12_BASE64` (and `NUQATI_WALLET_WWDR_BASE64`) are set on the API, the route answers 503
  and the app shows no button.
- **Not in it yet:** the card does not update by itself (the driver presses the button again); Android (Google Wallet).
- **Not verified:** signed only with a made-up certificate in tests; Apple's Wallet has not opened one. Compiled in CI.
- Tests: `backend/test_wallet_card_logic.py`, `backend/test_wallet_card_postgres.py` (live), `backend/test_driver_wallet_card_contract.py`.

### Changed: the score widgets show the last 7 days, not the month

Asked for (2026-12-10): "I need the score for weekly not monthly".

- `GET /api/v1/mobile/score-summary` now scores the driver's trips of the **last 7 days**, the same window as the dashboard's
  weekly risk list. Trips and distance on the wide widget are for the same 7 days.
- The iPhone and Android widgets read "Last 7 days" (Arabic and Urdu too).
- Tests: `backend/test_mobile_score_summary_postgres.py`, the two widget contracts.

### Fixed: the iPhone release failed to sign the score widget (App Group)

The first TestFlight run with the widget stopped at "Archive and sign": the widget's provisioning profile "doesn't match the
entitlements file's value for the com.apple.security.application-groups entitlement". Automatic signing makes the profile but
cannot create an App Group.

- The app and the widget now share the score through one **keychain group** (`<team>.<app id>.widget`) instead of an App Group.
  Every signing profile already allows the team's own keychain groups, so nothing has to be set up in the Apple Developer account.
- The app's own keychain group stays first, so the sign-in and everything else the app keeps stay where they are.
- The score is readable while the phone is locked (for the Lock Screen gauge) and is never copied to another device.
- The build now refuses an App Group entitlement if one comes back. The privacy manifests no longer declare shared settings.
- **Not verified:** the simulator build in CI does not sign; the proof is the next TestFlight run.
- Tests: `backend/test_ios_score_widget_contract.py`.

### Added: the score on the Android home screen (driver app widget)

Asked for (2026-12-10): "build for Android as well", after the iPhone widget (the entry below).

- **One widget that can be resized:** two cells by two it shows the score this month in a coloured ring with the level in words;
  dragged wider it adds last trip, trips and distance this month, and when it was updated. A tap opens the app.
- The same number, colours, words (English, Arabic, Urdu) and Western digits as the iPhone widget, from the same
  `GET /api/v1/mobile/score-summary`. The app hands the numbers over when it opens, comes back and every ten minutes while open;
  the widget has no network. Signed out: "Open Nuqati".
- Android has no Lock Screen widgets for apps, so there is no gauge there.
- **Build:** `ops/android/add_score_widget.py` puts the widget's code, layouts and manifest line into the generated project
  (`build-android.yml`, `build-driver-release.yml`). No new permission.
- **Not verified:** compiled in CI only; not seen on a phone. Needs a new app release.
- Tests: `backend/test_android_score_widget_contract.py`.

### Added: the score on the iPhone Home Screen and Lock Screen (driver app widget)

Asked for (2026-12-10), with a video of an app icon resized into a widget: show the driver his score as a number.

- **Three widgets:** small (the score in a coloured ring, "This month", the level in words), wide (the ring with last trip, trips and
  distance this month, and when it was updated) and a round Lock Screen gauge beside the clock.
- **The number** is the driver's own safety score for the current month (Riyadh), worked out by the same function as the dashboard:
  new `GET /api/v1/mobile/score-summary`. Green, amber and red as in the app; Western digits; English, Arabic and Urdu.
- **How it gets there:** the app asks the server when it opens, when it comes back and every ten minutes while open, and hands the
  numbers to the widget through an App Group. The widget itself has no network and holds nothing that names the driver, the
  vehicle or a place. Signed out: "Open Nuqati".
- **Build:** the widget is a second target, added to the generated Xcode project by `ops/ios/add_score_widget.rb` (bundle id
  `<app id>.ScoreWidget`, App Group `group.<app id>`, iOS 17 or later). The app's privacy manifest declares the shared storage.
- **Not in it:** the rank among drivers (the sketch showed one; it needs every driver's score worked out on each refresh).
- **Not verified:** compiled and started on the simulator in CI only. The first TestFlight release must register the widget's
  identifier and the App Group with Apple; if signing refuses, enable "App Groups" for the app in the Apple Developer account.
- Android has no widget yet.
- Tests: `backend/test_ios_score_widget_contract.py`, `backend/test_mobile_score_summary_postgres.py` (live),
  `driver_app/test/driver_help_test.dart`.

### Added: the driver app follows its company's features

The app side of "company features of the driver app" (the entry below).

- The app reads its company's switches when it signs in and every two minutes, and keeps the last answer for a start with no
  internet. A feature turned off is not drawn: Passenger Mode, Request workshop help, Vehicle cleaning photos, Vehicle handover,
  Periodic maintenance (card, oil estimate, odometer prompts), My documents (tile and reminder), Messages, My awards, Driving coach.
- The pull-down panel on Home goes when none of its four entries is on. With Messages off there is no "new" mark.
- A server not yet updated, or a feature this app version does not know, hides nothing.
- Needs a new app release; phones on an older release keep showing everything.
- Tests: `backend/test_driver_company_features_contract.py`, `driver_app/test/driver_help_test.dart`. Not tried on a phone.

### Added: company features of the driver app (server and dashboard)

Asked for (2026-12-09): the Super Admin controls, for each company, which features its drivers have in the app (for example no
vehicle cleaning, no passenger mode, no workshop help), chosen when the company is created and changeable later.

- **Nine switches**, all on until turned off: Passenger Mode, Request workshop help, Vehicle cleaning photos, Vehicle handover,
  Periodic maintenance, My documents, Messages, My awards, Driving coach.
- **Dashboard, Companies:** "+ Add company" has a "Driver app features" list; the company editor has a "Driver app features" panel
  with its own Save button. Super Admin only.
- **App only:** a feature turned off disappears from the driver app. The dashboard keeps its pages and everything recorded; turning
  it on again brings it back. Driving itself (trips, events, score) cannot be turned off here.
- **Server:** `GET` / `PUT /api/v1/companies/{id}/app-features` (change: Super Admin; read: the company's own staff), audited
  `company.app_features_update`. The app receives `features` in `/api/v1/mobile/me`. Kept in `app_settings`; no database change.
- The app side (hiding the buttons) is the next pull request; until that app release, phones show everything as today.
- The server does not refuse a turned-off feature: an older app that still shows the button keeps working.
- Tests: `backend/test_company_features_logic.py`, `backend/test_company_features_postgres.py` (live), `web/tests/companyFeatures.test.ts`.
### Added: cleaning photos work with no internet (driver app)

Asked for (2026-12-09): the driver takes the cleaning photos and submits even with no internet; once the internet is back they
reach the dashboard.

- The photos are **saved on the phone first**, then sent. With no internet the driver sees "Saved on your phone. The photos will be
  sent when the internet is back." and the button reads "Saved · N photos send when online".
- They are sent by themselves: when the connection returns, when the app is opened or comes back to the front, and every ten
  minutes while it is open. A press on the button also tries.
- Each photo carries the time it was taken, so the dashboard shows it on the day it was taken, even if it arrives the next day.
- A photo leaves the phone only when the server has it, or refuses it for good (for example the day already has four photos).
- The photos belong to the driver who took them: another driver signing in on the same phone does not send them.
- A saved photo is dropped after 72 hours (the server would not keep it longer).
- **Limit:** the app must be opened once with internet for the photos to go; they are not sent while the app is fully closed.
- Needs the server side (the entry below) deployed first, and a new app release. Not tried on a phone; compiled and tested in CI.
- Tests: `backend/test_driver_cleaning_offline_contract.py`, `driver_app/test/driver_help_test.dart`, `driver_app/test/driving_board_test.dart`.

### Added: cleaning photos taken with no internet are sent later (server side)

Asked for (2026-12-09): the driver takes the cleaning photos and submits even with no internet; once the internet is back they
reach the dashboard.

- `POST /api/v1/mobile/cleaning/photo` takes an optional `taken_at`: when the photo was taken on the phone. The photo then counts
  for **that day** (the driver's day in Riyadh), not for the day it arrives, and it is kept 72 hours from when it was taken.
- The moment is believed only inside those 72 hours and not in the future (five minutes allowed for the phone's clock); anything
  else counts as now. An app that sends no moment works as before.
- A saved photo that the phone sends twice (it never heard the first answer) is stored once.
- The limit of four photos is for each day.
- No database change. The app side (saving on the phone and sending when online) is the next pull request.
- Tests: `backend/test_vehicle_cleaning_postgres.py` (live, the first for these routes), `backend/test_fleet_documents_logic.py`.

### Added: five vehicle classes (motorcycle, light vehicle, medium truck, heavy truck, bus)

Asked for (2026-12-09): more classes than light and heavy; after a look at the leading products and the Saudi inspection bands
the owner chose "all five, include the bus".

| Code | Class | Covers |
|---|---|---|
| MC | Motorcycle | delivery bikes and scooters |
| LV | Light vehicle | cars, SUVs, pickups and vans up to 3.5 t |
| MT | Medium truck | 3.5 to 12 t: box trucks, small tippers |
| HV | Heavy truck | above 12 t: tractor heads, trailers, tankers |
| BU | Bus | minibuses and coaches |

- **Nothing changes for existing vehicles.** Each keeps its class; HV is now named "Heavy truck". A vehicle between 3.5 and 12 t,
  a bus or a motorcycle is moved to its class by hand on the vehicle page.
- **Event rules:** each class can have its own values (speed limit, harsh and aggressive acceleration and braking), as LV and HV
  could. A class without its own values follows the company default. Order unchanged: vehicle, group, class, company.
- **Ready-made sensitivity** for each class (harsh acceleration and braking, m/s2; low / normal / high): motorcycle 4.0 / 3.4 / 2.8,
  light 3.6 / 3.0 / 2.5, medium truck 3.2 / 2.7 / 2.2, heavy truck 2.9 / 2.4 / 2.0, bus 2.5 / 2.1 / 1.8. Light and heavy are as
  they were; the three new rows are Nuqati's own starting points, to tune after real trips.
- **Vehicle page:** the type list has the five, each with what it covers. Trucks and buses list the heavy makes; a motorcycle lists
  20 bike makes and its model is typed.
- **Also:** the class filter of the vehicle list, the badges (lists, live tracking, trips), service programs "for a class".
- **Database (revision 0027):** only the two rules that say which codes are allowed are replaced; no row is changed.
- **Apps:** no change needed; the phone already receives the values of the vehicle its driver holds.
- **Not done:** cornering is still one company-wide value (not per class); phone-use points apply to every class alike.
- Tests: `backend/test_five_vehicle_classes_contract.py`, `backend/test_event_rules_postgres.py` (live), `web/tests/vehicleClasses.test.ts`.

### Changed: each phone use takes two points off the safety score (server, dashboard, reports)

Asked for (2026-12-08): "add it to the dashboard score too", after the same change in the driver app.

- Each phone call, phone text and camera observation reported **during one of the scored trips** takes **2 flat points** off the
  100-point safety score (`calculate_safety_score`). It appears in the breakdown as `phone_use` (count and points).
- Everything that uses the score follows: the risk list, monthly and scheduled reports, the Overview, driver recognition and
  challenges, and the official trip score shown in the app.
- Past periods change too when they are worked out again: phone use already recorded during past trips now counts.
- **Not changed:** the Flexible RAG model (lower is better; there is no 100 to take points from).
- A phone use counts once, only inside a trip of the same driver (two minutes allowed for the phone's clock).
- No database change. Tests: `backend/test_phone_use_score_postgres.py` (live), `backend/test_phone_use_score_contract.py`.
### Changed: each phone use takes two points off the trip's 100 (driver app)

Asked for (2026-12-08): "the phone use should deduct from the points 100, two points". Until now phone use was shown only.

- Each phone call, each phone text and each camera observation while driving takes **2 points** off the trip's 100 in the app
  ("My points"), the same as any other warning. The points drop at once and the trip's final points count it.
- The "Phone use" tile still shows how many.
- The safety score on the dashboard and in the reports takes the same 2 points (the entry above).
- Needs a new app release. Not tried on a phone; compiled in CI.
- Tests: `backend/test_driver_phone_use_count_contract.py`.

### Added: the app records a phone call and phone text while driving (driver app, Android and iPhone)

Asked for (2026-12-08). Needs a new app release. Merge after the server part.

- **Two events**, both counted under "Phone use" in the app and sent to the dashboard by their own names, only during a trip
  above the company's speed (20 km/h unless changed), never in privacy mode:
  - **Phone call:** any call in progress, the phone's own or an app's (WhatsApp and the like).
  - **Phone text:** the phone in use for something that is not a call or a map.
- **How phone text is known**
  - *Android:* the screen is unlocked and an app other than a map, Nuqati, the home screen or the dialer is in front. The driver
    allows "Usage access" once (a small strip on Home explains why and opens the setting). Only the kind of app is used; its
    name and its content never leave the phone. Android does not let an app see another app's keyboard.
  - *iPhone:* the screen is unlocked and the phone is being held and moved. iOS tells an app nothing about other apps or the
    keyboard. A phone in a holder showing a map does not count: the vehicle turning is taken out, only tipping counts.
- It must last 5 seconds, and the same kind counts again only after 5 minutes. The driver gets a polite warning for each.
- The score is not changed (shown for coaching, as chosen).
- **Limits:** it cannot tell the driver from a passenger holding the driver's phone; a second phone is not seen; on iPhone
  holding the phone still enough is not seen, and a phone with no passcode always reads as unlocked; a route shown inside an
  app that is not a map app (a delivery app, for example) counts as phone text on Android; if the app has been closed
  completely, nothing is recorded.
- **Not verified:** no phone has run this. The iPhone threshold (tipping faster than 0.3 rad/s in three of ten readings over
  five seconds) is a first value and needs real drives to tune.
- Tests: `driver_app/test/driver_help_test.dart` (CI), `backend/test_driver_phone_call_text_contract.py`.

### Added: two phone-use events, a phone call and phone text while driving (server and dashboard)

Asked for (2026-12-08): know when a driver uses the phone above 20 km/h (or the company's own speed): a phone call is one event,
typing or using an app that is not a map is another; both count as "Phone use" in the app and are two events in the system.

- **Two events:** `phone_call_driving` (a call in progress) and `phone_text_driving` (the phone in use for something that is not
  a call or a map). The server accepts both from the app; the two older names stay accepted for phones that have not updated.
- **Speed:** the company setting is now worded "Phone use while driving (call, typing, apps) counts above (km/h)" and starts at
  20 (it was 30). A company that saved its own value keeps it.
- **Dashboard:** the section is now "Phone use while driving": each event by its own name, with a count of calls and of phone
  text, the speed and the time.
- **Shown for coaching:** these events do not change the safety score (the owner's choice, until their accuracy is known).
- **What a phone cannot tell:** on iPhone an app is not told which other app is open or whether the keyboard is used, so phone
  text there means "unlocked and being held and moved". On Android the driver must allow "Usage access" once. Neither can tell
  the driver from a passenger holding the driver's phone.
- **Not done here:** the app sends the two events in its own pull request.
- Tests: `web/tests/phoneUse.test.ts`, `backend/test_driver_camera_use_contract.py`.

### Changed: the driving coach comes before the three buttons; the Low Power Mode notice is a small strip (driver app)

Asked for (2026-12-08, from the phone): on "My points", "Your driving coach" before Passenger Mode, Request workshop help and
Vehicle cleaning photos; and a smaller Low Power Mode message, because the big one took the top of every page.

- **Home:** "Your driving coach" is now directly under the score, above the three buttons. Nothing else moved.
- **Low Power Mode / Battery Saver notice:** one bold line, one short line ("Nuqati can miss trips. Please turn it off.") and two
  small buttons: about a third of its former height. The full explanation is still in the window that opens once when the mode
  is found on. It still cannot be dismissed while the mode is on.
- Needs a new app release. Not tried on a phone; compiled and tested in CI.
- Also: one of the load-test tool's own tests read a count a moment too early and could fail at random; fixed.
- Tests: `driver_app/test/driver_help_test.dart`, `backend/test_driver_home_coach_first_contract.py`.

### Fixed: two checks that failed for reasons of their own (CI only)

- **Secret scan:** it reported the made-up password that the driver form's tests type in (`a-long-private-1`, added when driver
  passwords began to need a digit). It opens nothing. The scan now knows it, in those two test files only.
- **Photo check in Chrome:** one check looked at the screen a moment before the block had redrawn; it now waits for it.
- No change to the product.

### Fixed: requests lost on idle connections under load (server, proxy and the load test)

Found in the review of 2026-12-08: the load test failed on the first run of most pull requests (10 to 20 of 900 burst requests
without an answer, nothing in the server's log).

- **Cause:** the API closed a connection after 5 idle seconds (uvicorn's default) while whoever was in front of it still meant to
  use it. A request sent at that moment failed.
- **Server:** the API now keeps idle connections for 75 seconds, and the proxy (Caddy) closes its own after 30 seconds, so the
  proxy is always first to close.
- **Load test:** like every real HTTP client, it now opens a new connection when the server has closed an idle one, and reports
  how often (`reconnects`). A failure on a new connection still counts as a lost request.
- Tests: `backend/test_loadtest_tools.py`, `backend/test_migrations.py`; docs/OPERATIONS.md section 8.
- **Not verified on production:** whether real phones ever met this depends on the proxies in front (Traefik and Caddy), which I
  cannot see.
### Changed: no debug in the apps; errors are reported to support and said politely (driver app and manager app)

Asked for: remove the debug from the apps; handle errors, send them to the system and show polite messages. Needs a new release
of both apps to reach phones.

- **Removed:** the bug icon in the driver app's title bar and its "Nuqati diagnostics" window. The app's log still reaches
  support on the server, as before.
- **Test builds are release builds:** the test APKs of both apps are no longer built in debug mode (they were about 174 MB and
  154 MB; a release build is about a third of that). They are signed with a test key and are still not for Google Play.
- **Errors are reported:** an error that is not the network is sent to the server with what went wrong and where in the code,
  the app version and the phone's system. Long numbers, e-mail addresses, tokens and coordinates are replaced first. Nothing is
  written to the phone's storage; a report waits in memory until the phone is signed in and online.
- **Polite messages:** instead of raw text such as "Exception: ..." or "FormatException", the person reads "Sorry, something
  went wrong. We have told our support team and they will look into it. Please try again. Reference: E-7KQ2M9". The server's
  own sentences (for example "The odometer is lower") and the network sentences are shown as before.
- **A part of a screen that fails to draw** shows a calm box with the same words and the reference, instead of a grey or red box.
- **Not caught:** a crash in the phone's own code (not Flutter) closes the app before it can report; those are in the Google
  Play and App Store crash pages.
- **Not verified:** no phone has run this; the Dart is compiled and tested only in CI.
- Tests: `driver_app/test/driving_board_test.dart` (CI), `backend/test_apps_polite_errors_contract.py`.

### Added: the apps' errors reach support; two security fixes (server and dashboard)

Asked for: handle errors in the apps, send them to the system and to support; check for vulnerabilities.

- **App error reports:** a signed-in phone (driver app or manager app) sends what went wrong and where in the code. The same
  error from the same account is one line that counts. Each report has a short reference (E-7KQ2M9) that the person sees.
- **For support:** the App Diagnostics page shows the reports to a Super Admin only: find one by its reference, see the app,
  the app version, the phone's system, how often and since when, and mark it resolved with a note.
- **No personal data in a report:** long numbers, e-mail addresses, tokens, the query of an address and anything that looks
  like a coordinate are replaced on the phone and again on the server. Reports are kept 90 days.
- **Fixed (security):** an imported geofence sheet that is small on the wire but unpacks to more than 20 MB is refused before
  it is opened (it could have used up the server's memory).
- **Fixed (security):** in the monthly report exports (CSV and Excel) and the e-mailed report, a name that begins with =, +, -
  or @ is written as text, so a spreadsheet program does not run it as a formula.
- Database: revision 0026 adds `app_error_reports`. Nothing existing changes.
- **Not done here:** the apps start sending in their own pull request; until then the list stays empty.
- Tests: `backend/test_app_errors_logic.py`, `backend/test_app_errors_postgres.py` (real database, in CI),
  `web/tests/appErrors.test.ts`.

### Added: badges, challenges and the driver's own place on "My awards" (driver app)

Asked for: drivers see their rank and badges in the app. Step 3 of 3, part 2. Needs a new app release to reach phones.

- **My badges:** monthly medals, most improved, challenges won, kilometres without a driving event, clean vehicle; and how far
  the next kilometre badge is.
- **Challenges:** for each challenge of the company: its rule, the days left, the reward, the top three and the driver's own
  place ("Your place: 5 of 14"), or what is missing to be ranked. The rest of the list is never sent to the phone.
- **Cleanest vehicle** of last month.
- A driver who hid his name is shown to the others as "A driver (name hidden)".
- English, Arabic and Urdu. An older server, or a failure, leaves the page as it was.
- Tests: `driver_app/test/driver_awards_test.dart` (run in CI), `backend/test_driver_awards_contract.py`.
- **Not verified:** no phone has run it; the Dart is compiled and tested only in CI.

### Added: driver challenges with a live leaderboard, badges and the cleanest vehicle of the month (server and dashboard)

Asked for: Driver Recognition like the leading products. Step 3 of 3, part 1 (part 2 is the driver app).

- **Challenges:** a manager sets a contest: a name, a rule, the first and last day (at most 92 days), the reward in words and a
  least distance. Rules: best safety score, fewest speeding events, smoothest driving, cleanest vehicle.
- **Live leaderboard** on the Driver Recognition page, above the monthly award. Equal drivers share the place; a driver under
  the least distance is listed with that reason, not ranked.
- **Closing:** after the last day the manager closes the challenge. The result is then fixed, and all drivers can be told in one
  message; a winner who hid his name is not named.
- **Cleanest vehicle of the month:** the drivers with the most days with a cleaning photo (at least 8), shown on the page. It is
  an award of its own; cleaning stays out of the safety score. It has no certificate.
- **For the driver app (shown after the next app update):** a driver's badges (monthly medals, most improved, challenges won,
  kilometres since the last driving event at 1,000 / 5,000 / 10,000 / 25,000, a vehicle cleaned on 20 of the last 30 days), and
  for each challenge the top three, his own place and how many take part. Never the whole list.
- The monthly award, certificates and "most improved" are unchanged.
- Database: revision 0025 adds `recognition_challenges` and `recognition_challenge_results`. Nothing existing changes.
- **Not done:** badges and challenge results have no certificate; a challenge is for the whole company, not for a site or group;
  the driver app does not show any of this until its own update.
- Tests: `backend/test_recognition_challenges_logic.py`, `backend/test_recognition_challenges_postgres.py` (real database, in
  CI), `web/tests/recognitionChallenges.test.ts`.

### Added: geofence types, the longest visit, a report for each zone, and import from Excel (server and dashboard)

Asked for: the Geofence Location page like the leading products. Step 2 of 3 (next: Driver Recognition).

- **Types:** a zone is a Customer, Depot, Workshop, Fuel, Restricted, Other, or a type the company names. Each type has its
  colour on the map and in the list, and the list and map can be filtered by type. A zone made before types existed shows as
  Restricted or Other from its mode. What a zone does is unchanged: its mode and speed limit.
- **Longest visit:** a zone may say how long a visit should last (5 minutes to 30 days). A longer stay is marked in "Time
  inside geofences", a red line on that page says how many vehicles are over the limit right now, and the Overview's "needs
  attention" strip shows the same.
- **A report for each zone:** visits, average and longest time inside, vehicles inside now and stays that were too long; choose
  a zone to see only its visits.
- **Import from Excel:** many circle zones from one .xlsx or CSV sheet (a sheet to fill in can be downloaded). The sheet is
  checked first and every wrong row is named; nothing is added until all rows are good. Titles may be English or Arabic.
- A company may now have 300 zones (was 100). To keep GPS upload fast with more zones, each GPS point reads the vehicle's open
  visits once instead of once for each zone.
- Drawing, editing, vehicles of a zone and speed limits are unchanged. No database change (types and limits are saved with the
  zone).
- **Not done:** no notification is sent when a visit runs too long (it is shown on the two pages); polygons cannot be imported;
  no address search on the map.
- Tests: `backend/test_geofence_zone_logic.py`, `backend/test_geofence_zone_postgres.py` (real database, in CI),
  `web/tests/geofenceZones.test.ts`.

### Added: the Overview opens with what needs attention and the fleet's safety picture (server and dashboard)

Asked for: the Overview page like the leading products. Step 1 of 3 (then Geofence Location, then Driver Recognition).

- **Needs attention today**, first on the page: open SOS alerts, overdue workshop tickets, overdue services, expired documents,
  then services due soon, documents expiring within 30 days and other open tickets. Each line opens its page. With nothing to
  show it says so.
- **Fleet safety score** for the last 28 days, with the change against the 28 days before. It is the company's own score, worked
  out for the whole fleet as it is for one driver.
- **Target:** a manager sets the score the company aims at (50 to 100); the page says how far the fleet is from it.
- **Eight weeks** of the score as a line, with the target on it.
- **What lowers the score:** the behaviours behind it, the costliest first, with events and points.
- **Best drivers** and **Need coaching:** five each over the same 28 days; a driver is never in both.
- Always "now": the page's date range still drives the charts under it, which are unchanged.
- No database change (the target is a company setting).
- **Not done:** vehicles that stopped reporting are not in the strip; the score cannot be compared across sites or groups yet.
- Tests: `backend/test_overview_insights_logic.py`, `backend/test_overview_insights_postgres.py` (real database, in CI),
  `web/tests/overviewInsights.test.ts`.
### Fixed: the app tour's buttons stay in view (driver app)

- With long text (a small phone, a large font) the whole tour card scrolled, and Next, Back and Skip could go below the edge.
  Now only the text scrolls. Found by the tour's own widget test the first time CI ran it (#148 was merged before its checks ran).

### Changed: the tours take people around, and cover what was added (dashboard and driver app)

Asked for: update the tour of the dashboard and of the apps for the many features added; in the app, take the person around
instead of showing everything in one place.

- **Driver app:** each step now opens the page it talks about: Home, the pull-down for the vehicle and messages, Driving,
  Settings, and back to Home. The card sits at the bottom so the page is seen above it, and says where you are ("Driving · 6/9").
  New steps: the buttons on Home (Passenger Mode, workshop help, cleaning photos) and My documents. Skip or Done returns to Home.
- **Passenger accounts** get their own short tour of the passenger home (SOS circle, bus check-in, my bus and attendance);
  before, they had none.
- **Dashboard:** the tour opens each page as it explains it (Vehicles, Drivers, Live Tracking, Vehicle Handover, Messages,
  Geofences, Event rules, Maintenance Alerts, Workshop Requests, Reports, Roles & Access), puts the spotlight on that page's menu
  button, and dims the page less so it can be seen. It only opens pages the person has, and returns to the page he was on.
- 21 steps for a Super Admin (fewer for other roles), covering: documents in the forms, passengers, speed colours, cleaning
  photos, document reminders, SOS and attendance, event rules at three levels, service reminders and programs, workshop tickets,
  custom roles, and the 8-character driver password.
- **Shown once more:** because the tours were rewritten, each person sees the new one once (dashboard and app), then only on
  request (account menu > Tour; Settings > App tour).
- Tests: `backend/test_web_tour_contract.py`, `backend/test_driver_app_tour_contract.py`, `driver_app/test/driving_board_test.dart`.

### Changed: Workshop Requests becomes a ticket desk (server and dashboard)

Asked for: develop the Workshop Requests page the way the leading products do it (a ticketing system), keeping every feature.

- **Every request is a ticket** with a priority (Critical, High, Medium, Low), someone it is assigned to, a due day and a cost.
  A driver's towing request starts High, the others Medium. The due day comes from the priority (same day, 1, 3 or 7 days) and
  can be changed. A ticket still open after its due day is **Overdue**.
- **Counters on top:** Open, New, In progress, Awaiting parts, At workshop, Overdue, Resolved; pressing one narrows the list.
- **The list** shows open tickets first, the highest priority first, with age and due day. The seven states, the date range and
  the search stay.
- **Opening a ticket** shows its fields, the place the driver shared, and a **timeline**: the opening, every change and every
  note, with who and when. Notes are for the team; "Advice / resolution" is what the driver reads.
- **A manager can open a ticket** for a vehicle. It belongs to the vehicle's driver, who sees it in his app.
- **From a service reminder:** a due reminder has a "Ticket" button; one open ticket per reminder.
- **The driver is told** in the app (a message with a notification) each time the state of his request changes.
- Workshop phone numbers are unchanged: one list, set by the Super Admin.
- Database revision 0024 (nine new columns on `workshop_assistance_requests`, new table `workshop_ticket_events`). Requests that
  exist become Medium tickets with no due day; nothing else about them changes.
- **Not done:** the assignee is a name you type (not a user account with its own inbox); no photos on a ticket; no parts or
  labour lines; the app shows the state and the note of a request as before, not the timeline.
- Tests: `backend/test_workshop_tickets_logic.py`, `backend/test_workshop_tickets_postgres.py` (real database, in CI),
  `web/tests/workshopTickets.test.ts`.

### Changed: Maintenance Alerts becomes service reminders, with service programs (server and dashboard)

Asked for: develop the Maintenance Alerts page the way the leading fleet products do it, keep every feature, and let the company
admin add service reminders for each vehicle (engine oil, gear oil and all related services). Fleet managers too; a custom role
can take it away. Programs for vehicle groups were chosen by the owner.

- **Who:** company admins and fleet managers now add, change and delete reminders (before: the Super Admin only).
- **Which services:** 21 instead of 4: engine oil, oil filter, gear oil, differential oil, air / AC / fuel filters, spark plugs,
  brake pads and fluid, coolant, power steering fluid, battery, tyres, tyre rotation, alignment, timing belt, AC service, wipers,
  general inspection, and a service you name yourself.
- **When due:** by km, by months, or both, whichever comes first, each with its own "due soon" warning.
- **Reminders screen:** counts of Overdue / Due soon / OK, one list of every reminder with the most urgent first, a bar of how
  much of the interval is used, what is left, and an expected day (forecast from the vehicle's own daily distance).
- **Done:** one press records the service and starts the reminder again from that reading and day.
- **Service programs:** a named set of services with their intervals for all vehicles, a class, or a vehicle group. "Apply to
  vehicles" writes it onto each vehicle: a vehicle keeps its last service, a missing reminder starts from its odometer and today.
- **Eight tabs became four:** Reminders, Odometers, Service history, Oil-life estimator. The pages that were tabs are still
  there, in a second row.
- The driver's app keeps its four services exactly as before; the new ones are on the dashboard until the app learns them.
- Database revision 0023 (five new columns on `maintenance_schedules`, `service_programs`, `service_program_items`). Every
  reminder that exists keeps working unchanged.
- **Not done:** no phone notification for the new services or for time limits yet; no "open a workshop ticket" from a reminder
  yet (comes with the workshop tickets); suggested intervals are usual starting points, not manufacturers' schedules.
- Tests: `backend/test_service_reminders_logic.py`, `backend/test_service_reminders_postgres.py` (real database, in CI),
  `web/tests/serviceReminders.test.ts`.

### Changed: an inactive account signs out at once; driver password of 8; document reminder on Home (driver app)

- **Inactive account:** when a manager makes a driver inactive, sign-out no longer waits for the trip to end. The app asks the
  server; if the account is inactive, the trip is closed on the phone and the driver is signed out. Without internet nothing
  changes (the trip keeps recording).
- **Password:** changing the password in Settings needs 8 or more characters with letters and numbers (was 12).
- **Documents:** while a document of the driver, or of the vehicle he is linked to, is expired or within 30 days of expiring, Home
  shows one line naming the most urgent one; a tap opens My documents. Read when the app starts and about once an hour.
- Tests: `driver_app/test/driving_board_test.dart`, `backend/test_app_inactive_signout_reminder_contract.py`.
### Changed: documents inside the vehicle and driver forms, cleaning under Vehicle Handover, driver password of 8, document reminders (server and dashboard)

Asked for: no separate Documents page (documents are fields of the vehicle and of the driver: add, save, delete); reminders in
the app for the driver's documents and those of the vehicle he drives; Vehicle Cleaning under Vehicle Handover; a driver's
password of 8 with letters and numbers.

- **Documents** are a section of the vehicle's form (inspection, insurance, registration) and of the driver's form (licence,
  Iqama): photo or PDF, expiry date, Save and Delete for each. The Documents page is removed from the menu.
- **Vehicle cleaning** is a view of Vehicle Handover ("Handover & condition" / "Vehicle cleaning"); its own menu item is removed.
- **Reminders:** a driver gets a message in the app (with a notification) 30, 14, 7, 3 and 1 days before a document expires, on
  the day, and weekly while it stays expired. His own documents, and those of the vehicle he holds that day. One message a day
  at most, between 09:00 and 21:00 Riyadh time, in English and Arabic.
- **Driver password:** 8 or more characters with at least one letter and one number (symbols allowed, not required), where a
  driver's password is set: adding a driver, a manager's typed reset, the driver's own change. Dashboard accounts keep 12.
- Custom roles: the pages "Documents" and "Vehicle Cleaning" are gone; documents follow Vehicles / Drivers / Passengers and
  cleaning follows Vehicle Handover.
- **Not done:** the dashboard no longer has one list of every expiring document across the fleet; a manager sees a document's
  state by opening the vehicle or driver.
- Tests: `backend/test_driver_password.py`, `backend/test_fleet_documents_logic.py`, `backend/test_web_documents_cleaning_contract.py`.

### Changed: event rules follow the vehicle at three levels; one "Event rules" tab (server and dashboard)

Asked for: review the Configuration page against the leading fleet products, make the events apply to the vehicle rather than the
driver (one driver can drive light and heavy), allow groups with their own settings, and merge "Event thresholds" and
"Detection & GPS". The three-level model (company, group, vehicle) was chosen by the owner.

- **Three levels, the most specific wins:** a vehicle's own exception, else the rule of its group, else its class (LV / HV),
  else the company default. A driver is judged by the rule of the vehicle he is driving on that trip.
- **Vehicle groups** (Buses, Pickups, Tankers): a name and its vehicles; a vehicle is in one group. A group can have its own
  speed limit, harsh and aggressive values, and its own on/off switches for the seven driving events.
- **Single-vehicle exception** with the same settings.
- **One tab, "Event rules"**, replaces "Event thresholds" and "Detection & GPS": 1 company default and classes with the event
  switches, 2 groups, 3 a table of every vehicle showing which level judges it and its values. GPS conditions moved into a
  folded "Advanced" part. Nothing was removed.
- **Ready-made sensitivity** (Low, Normal, High, for light or heavy vehicles) fills acceleration and braking; own numbers still work.
  A preset never changes the speed limit.
- The same order is used where the server judges a trip, in what the phone is told, and in scores and reports (speed limit per trip).
  The apps need no update: the server sends each phone the values and switches of the vehicle its driver holds.
- Database revision 0022 (`vehicle_groups`, `vehicles.group_id`, `event_rule_overrides`). Nothing changes for any vehicle until a
  group or an exception is made.
- **Not done:** a per-vehicle score or report (events are still scored for the driver); geofence switches stay company-wide; the
  cornering value (Risk levels tab) stays company-wide.
- Tests: `backend/test_event_rules_logic.py`, `backend/test_event_rules_postgres.py` (real database, in CI), `web/tests/eventRules.test.ts`.

### Added: My documents and daily cleaning photos (driver app)

- **Settings > My documents.** The driver adds his driving licence and Iqama, and the periodic inspection (MVPI), insurance and
  registration of the vehicle he is linked to: a photo (taken now or chosen) and the expiry date, each on its own and none
  mandatory. He sees the state of each (valid, expires in N days, expired) and can view a photo. A vehicle's documents stay with
  the vehicle, so the next driver sees them.
- **Home: "Vehicle cleaning photos"**, a blue button under "Request workshop help". 1 to 4 photos, taken with the camera at that
  moment (saved photos cannot be chosen), sent together, once a day; then the button reads "Cleaned today ✓".
- The iPhone permission texts for the camera and photos now name these uses.
- Needs the server change "documents and cleaning" (revision 0020) to be deployed first. Not tested on a phone.
- Tests: `driver_app/test/driving_board_test.dart`, `backend/test_driver_documents_cleaning_contract.py`.
### Added: custom roles (access control per page) (server and dashboard)

Asked for: a company manager creates his users and chooses what each can see, add or delete. Three levels were agreed.

- **Roles & Access** (new page under Administration, for the Super Admin and company admins). A role has a name and, for each of
  23 pages, one level: **None**, **View**, or **Manage** (add, change and delete). The page also lists the company's users, sets
  each one's role, and adds a fleet manager or a representative.
- **Enforced on the server, on every request**, before anything else is decided. A role only reduces what the user's account type
  allows; all earlier checks still run, so a role can never give more. A user without a role is not affected at all.
- **Nobody gives more than he has.** Someone who holds a role himself can only make or give roles his own role covers.
- **A role that someone holds cannot be deleted** (deleting it would hand back full access).
- **The dashboard follows the role:** the menu shows only the pages it includes, a page it leaves out is never opened, and a
  view-only page says so at the top.
- Database revision 0021 (`company_roles`, `users.custom_role_id`). Every server route has a rule, and a test fails when a new
  route has none.
- **Not done:** on a view-only page the add, change and delete buttons are still drawn; pressing one is refused by the server with
  "Your role can view this page but not change it". Hiding each button is a later step.
- Tests: `backend/test_access_control.py`, `web/tests/access.test.ts`.

### Added: vehicle and driver documents, daily cleaning photos, a Passengers page (server and dashboard)

Asked for: the yearly periodic inspection (MVPI), insurance and registration of each vehicle; each driver's licence and Iqama, with
photo and expiry; passengers and drivers on two pages; daily photos of the cleaned vehicle.

- **Documents** (new page). Vehicles: periodic inspection (MVPI), insurance, registration. Drivers: driving licence, Iqama / ID.
  Each is a photo (optional) and an expiry date, shown as Valid, Expires in N days (30 days or fewer), Expired, No expiry date or
  Missing, the most urgent first. A manager adds, changes and deletes; the driver adds his own and his vehicle's from the app.
  A vehicle's documents stay with the vehicle when its driver changes.
- **Vehicle Cleaning** (new page beside Vehicle Handover). Each day's photos per driver, how many of the days he drove he also sent
  photos (cleaning rate), and Delete. Photos are removed 72 hours after they were taken; the line that it was done stays.
- **Passengers** (new page). The Drivers page lists drivers only; passengers have their own page with the same form.
- Database revision 0020 (`fleet_documents`, `vehicle_cleaning`, `vehicle_cleaning_photos`).
- **Not done: cleaning does not change the driving score yet.** The cleaning rate is shown; how many points a missed day costs
  needs a decision first.
- Tests: `backend/test_fleet_documents_logic.py`, `backend/test_web_documents_cleaning_contract.py`, `web/tests/documents.test.ts`.

### Changed: home page spacing; the points rule moved to Settings; three policies added (driver app)

Asked for, with a screenshot of the home page:

- **The sentence under the score ring** no longer touches the ring (14 of space above it, centred).
- **"2 pts per event · 3 severe" is removed** from the home page during a trip.
- **Settings has three new pages**, in English, Arabic and Urdu:
  - **Usage policy (سياسة الاستخدام):** a table of the five events (2 points each; 3 for excessive speeding, braking and
    acceleration), how trip points and colours are counted, what the overall score is, and the rules of using the app.
  - **Data policy (سياسة البيانات):** what is kept, what is not, why, who sees it, where it is kept.
  - **Privacy policy (سياسة الخصوصية):** who is responsible, the driver's choices in the app, his rights, how data is protected.
- Also: a gap between "Request workshop help" and the card under it (they touched in the screenshot).

The data and privacy pages state what the system does today (`docs/compliance/DATA_INVENTORY.md`). They promise no retention
period, because none is in force yet. **They are plain-language summaries, not legal documents: have them reviewed before they are
treated as the company's official policy.**

- Tests: `driver_app/test/driving_board_test.dart`, `backend/test_driver_policies_contract.py`.
### Changed: iPhone builds use Xcode 27 (iOS 27 SDK)

Apple's notice ITMS-90725 on build 16: from April 2027 an upload must be built with the iOS 27 SDK. Build 16 was built with the
iOS 26.5 SDK and was accepted; this is for the builds after it.

- The three iPhone workflows (`ci-ios.yml`, `build-ios.yml`, `release-ios.yml`) run on GitHub's `xcode-27` image instead of
  `macos-latest` (which is macOS 26 with Xcode 26).
- Each one checks first that Xcode is 27 or later and stops with a clear message if not.
- No app code changed.

### Added: speed colours on the trip map of Historical Tracking (dashboard)

Asked for: the same speed colours as Live Tracking and Passenger Trips.

- The route in the trip window is now drawn by speed: blue under 40 km/h, green 40 to 80, amber 80 to 120, red 120 and more, with
  a small legend at the top of the map. It was one blue line.
- During playback the part already driven is a lime glow under the route, so the colours stay visible.
- Speeding stretches and the marks of each violation are unchanged, on top.
- One rule for every map: `web/src/speedBands.ts` (test: `web/tests/speed_bands.test.ts`, which also checks the live map uses
  the same numbers).

### Changed: Passenger Mode is one-way for a trip (driver app and server)

Asked for: one press; no way back to driving during the trip; off again by itself for the next trip; a message when he tries.

- **On stays on.** Once Passenger Mode is on for the trip that is running (or the one that just ended), pressing the button shows
  "You cannot turn Passenger Mode off until this trip is done" and changes nothing.
- **It resets by itself.** The next trip starts with Passenger Mode OFF, as before.
- **Turning it on is asked once** during a trip ("Turn on Passenger Mode? ... You cannot turn it off until the trip is done").
- **Before any trip** (waiting), a press can still be taken back: there is no trip yet.
- **Server:** the driver's app can no longer turn a passenger trip back into a driving trip, on any route. A manager still can,
  from Passenger Trips.
- Tests: `backend/test_passenger_trips.py`, `backend/test_driver_passenger_button_contract.py`, `driver_app/test/driving_board_test.dart`.

### Changed: passenger button and workshop help (driver app)

Asked for, three notes:

1. **The passenger button is no longer on the Driving tab.** It is on Home only.
2. **It is a plain button, no card**, the same shape and size as "Request workshop help", directly above it. It keeps its words and
   colours: orange "Passenger Mode ON", light orange "Passenger Mode OFF". The small line of explanation under the title is gone.
3. **Workshop help:**
   - the description is optional: a request can be sent with only a category and the phone's position (server and app);
   - a new dialog in the app's own dark style: four tiles to choose from (manager, mechanic, electrician, towing), an optional
     description box, "Send with my location", and "Call instead" for the chosen category;
   - the two paragraphs under the form are removed. The send button itself says that the location goes with the request.

### Fixed: iPhone would not sign out after a trip had ended ("Trip in progress" while the home page said "Waiting for trip")

Reported with a screenshot. Sign-out also looks at the phone's own trip table. On iPhone a finished trip could stay open there (its
end not copied from the recorder yet, or a row that mirrored a trip the server ended itself), and then sign-out, privacy mode and app
updates were refused for good.

- Such a leftover is now closed (never deleted) each time records are copied from the recorder, and again just before sign-out
  decides. It ends at its last recorded position and uploads as a finished trip.
- Only on iPhone, and only when the recorder has no trip: a trip really in progress still stops sign-out.
- App Diagnostics now says which check refused a sign-out (`LOGOUT_BLOCKED_BY ...`) and when a leftover was closed
  (`IOS_LEFTOVER_TRIP_CLOSED`).
- Test: `backend/test_driver_ios_leftover_trip_contract.py`. Not tested on an iPhone.
### Added: edit a geofence; sign in as a user (Super Admin); managers switch driver and passenger (server and dashboard)

Asked for: change a zone after it is made; let the admin work inside a user's account to check a problem or help him add drivers or
geofences, without taking his username and password; and a passenger stays a passenger until his manager makes him a driver.

- **Edit a geofence.** Open a zone, "Edit zone": its values load into the form (name, shape, radius, mode, speed limit); click the
  map to move it; "Save changes". The zone keeps its id, so crossings already recorded stay with it, and its vehicles are kept.
- **Sign in as this user** (Users & Access, Super Admin only). A reason must be written. For 30 minutes the dashboard is that user's
  dashboard, with an amber strip on every page and "Return to my account". Rules:
  - only a company's dashboard account: never another Super Admin, never a driver's phone login, never a deactivated account;
  - everything done is recorded under the Super Admin's own name, marked "as <user>" (security audit and Change Log), and the start
    and the end are recorded in the user's company;
  - the user's password, e-mail, two-step sign-in, sign-out and other users' accounts cannot be changed in it;
  - it cannot be renewed, and it ends at once when the Super Admin signs out.
- **Driver or passenger.** Company admins and fleet managers now have "Make passenger" / "Make driver" in the drivers list (before,
  only the Super Admin could change the type). Making a driver a passenger unlinks his vehicle by the usual rules.
- Tests: `backend/test_impersonation.py`, `backend/test_zone_edit_and_kind_switch_contract.py`.

### Added: the passenger's home in the app (driver app, iPhone and Android)

Asked for: when a passenger signs in he sees none of the driver's details; a big panic circle; what leading passenger apps offer.

- **Who sees it:** an account the dashboard marks as Passenger. He gets one page and no tabs: no score, trips, vehicle, handover,
  maintenance or awards. The phone starts no trip tracking for him and never asks for "Always" location.
- **SOS circle:** hold for 3 seconds (a ring fills; letting go cancels). It is sent at once with the place the phone already knows;
  a better place follows to the same alert. If it cannot be sent the page says so in red and offers "Call the office".
- **Check in / Check out:** scan the QR code on the sticker inside the bus, or type its 6 characters. "I arrived safely" appears
  after a check-out, for 3 hours.
- **My bus:** plate, model, driver, "Show the bus on the map" (when the bus has a fresh position), Call driver, Call office.
- **Messages** from the company, and **My attendance** for the month.
- **Location:** read once for a check-in, a check-out and an SOS, and at no other time.
- **Switching:** if the administrator changes the account (driver to passenger or back) the app follows within about 2 minutes,
  never during a trip.
- New package: `mobile_scanner` (the camera that reads the QR code). The iPhone camera text now mentions scanning a bus code.
- Tests: `driver_app/test/driving_board_test.dart`, `backend/test_driver_passenger_account_contract.py`.

Needs the server change "passenger accounts" to be deployed. Not tested on a phone.
### Added: passenger accounts, attendance sheet and SOS alerts (server and dashboard)

Asked for: accounts for people who ride the company's buses, chosen as "Passenger" instead of "Driver" when the account is made; no
vehicle for them; an attendance sheet; a panic button.

- **Account type.** The driver form has "Account type": Driver or Passenger. A passenger has no vehicle section and no vehicle can be
  linked to one by any route. Changing a driver to a passenger unlinks his vehicle in the same save (not during a trip); changing
  back lets a vehicle be linked again. Passengers are left out of the score lists, the monthly reports and the connection alerts.
- **Attendance Sheet** (new page): one line per boarding (passenger, bus, check-in, check-out, time on board, arrived safely), by
  period and bus, with search and export to Excel (CSV). "Bus stickers" shows and prints each bus's QR code and its 6-letter code.
- **SOS Alerts** (new page): who, when, which bus, the place on the map, acknowledge with a note. While an SOS is open a red strip
  shows on every page, and the company's managers are e-mailed (when e-mail is set up on the server).
- **Privacy.** A passenger's place is sent with a check-in, a check-out and an SOS, and at no other time.
- Server: database revision 0019 (`drivers.kind`, `vehicles.boarding_code`, `passenger_attendance`, `sos_alerts`), routes in
  `backend/app/features/passenger_accounts.py`, rules in `backend/app/rider_rules.py`.
- Tests: `backend/test_rider_rules.py`, `backend/test_passenger_accounts_contract.py`, `web/tests/attendance.test.ts`,
  `web/tests/driver_form.test.ts`.

The passenger's side of the app (SOS circle, check in by QR, my bus, my attendance) is a separate change to the driver app.

### Changed: the passenger button has its own card above "Request workshop help" (driver app)

Asked for: the button was badly placed inside the driver's card. On Home it is now in a separate card directly above "Request workshop help". Its place at the top of the Driving page is unchanged.

Also asked for: no green "Driver mode". The button now always says Passenger: strong orange "Passenger Mode ON", light orange "Passenger Mode OFF".

### Changed: My awards has no "Hide my name" switch; the handover card shows the make's emblem (driver app)

Asked for: remove "Hide my name from other drivers", and show the vehicle's make on the handover card instead of the car shape.

- **My awards:** the "Hide my name from other drivers" switch is gone. Nothing changed on the server: a driver who had turned it on before is still shown as "A driver" to other drivers, and his own line still says so. See "To decide" below.
- **Vehicle card (handover and wherever the card is used):** the drawn car is replaced by an emblem of the make: the first letter of the make as typed for the vehicle ("Toyota Camry" gives T, "Audi A8" gives A) inside two rings. With no make typed it shows a small car.
- **Not done, on purpose:** the makers' own badges (Toyota, Nissan, Audi and so on). They are those companies' trademarks, so they are not drawn or shipped in the app.
- Tests: `driver_app/test/driver_awards_test.dart`, `driver_app/test/vehicle_handover_test.dart`, `backend/test_driver_cards_redesign_contract.py`.

To decide: drivers who hid their name earlier stay hidden and now have no way to change it in the app. Showing everyone's name again means overriding a choice those drivers made; it is a one-line change on the server once you say so.

### Added: Passenger / Driver button (driver app, iPhone and Android)

Asked for: a button the driver presses when he rides in someone else's car, before the trip, during it, and up to 30 seconds after it ends; pressing again goes back to driver. Needs the server entry below deployed.

- **The button** is on the Driving page and on Home. Orange **Passenger** while driving; once pressed it turns green and offers **Driver mode**, with one line saying what a tap does. English, Arabic and Urdu.
- **When it applies:**
  - during a trip: to that trip;
  - up to 30 seconds after a trip ended: to the trip that just ended;
  - with no trip: to the next trip, and to that one trip only. A press that is not followed by a trip within two hours is forgotten, so tomorrow's own driving is not lost.
- **What happens to the trip:** it is recorded and uploaded as always, marked as a passenger trip (the server's rules: no odometer, no score, listed under Passenger Trips). The mark travels with the trip, so it works offline; when the server already knows the trip it is told at once.
- **After a manager decided** a trip, the phone can no longer change it and says so.
- Tests: the rule and the button in `driver_app/test/driving_board_test.dart` (run by CI), `backend/test_driver_passenger_button_contract.py`.

To know: the counters on the Driving page still count while in passenger mode (they are the phone's own live view); the trip itself is not scored.

### Added: passenger trips, and trips the system ends (server and dashboard)

Asked for: a driver who rides in someone else's car must not have that trip counted as his driving; the manager can change a trip either way; a trip left active for more than 24 hours is completed by the system. The driver app's Passenger button is its own entry.

- **Passenger trip.** A trip can be marked as made as a passenger: by the driver in the app, or by a manager. It is uploaded and kept like any trip, with its route, but it is not the vehicle's and not the driver's driving:
  - nothing is added to the vehicle's odometer;
  - scores, awards, reports, the overview, the violation maps and "who was here" leave it out;
  - the live map does not move the driver's vehicle for it;
  - it does not hold the vehicle (handover is not blocked by it).
- **New page: Passenger Trips** (Fleet menu). The passenger trips of a period, each on the map. A manager can **make it a driving trip** (it then counts again and moves to Historical Tracking) or **delete** it (same rule and audit as any trip).
- **Historical Tracking:** the row menu of a trip has **Mark as a passenger trip** for when the driver forgot the button. The trip leaves the table and is listed under Passenger Trips.
- **Odometer on a change:** marking a finished trip takes its distance back out of the odometer, unmarking puts it in. When someone typed an odometer reading after the trip, that reading is the truth and nothing is changed.
- **Who can change it:** the driver's app during the trip and for 10 minutes after it ended; a manager (Super Admin, company admin, fleet manager) at any time, recorded in the security audit as `trip.passenger_mark`. After a manager's decision the driver's app can no longer change that trip.
- **Trips the system ends.** A trip still active 24 hours after it began, for which the server has received nothing for an hour (so a phone still uploading an old trip is not cut off), is completed by the server about every ten minutes. It ends at the phone's own end time if there is one, otherwise at its last GPS point, and never later than the start of the driver's next trip. It can then be reviewed or deleted like any completed trip. Audit action `trip.system_end`.
- Database: revision `0018` adds `trips.is_passenger`, `passenger_set_by`, `passenger_set_at`, `last_upload_at`, `system_ended`. Existing trips are driving trips.
- API: `passenger` on trip start and finish (optional; older apps send nothing), `POST /api/v1/mobile/trips/{id}/passenger`, `POST /api/v1/fleet/trips/{id}/passenger`, `passenger=true` on `GET /api/v1/fleet/trips/search`.
- Tests: `backend/test_passenger_trips.py` (the rules without a database, and the wiring).

### Added: Historical Tracking on a map: a vehicle's day, violation hotspots, "who was here?" (dashboard and server)

Asked for: make Historical Tracking more powerful, in the layout of Live Tracking.

Historical Tracking has two views now, **Trips** (the table, filters and trip dialog, unchanged) and **Map** (new). The Map view is the Live Tracking layout: list on the left, map filling the page.

- **Day.** Choose a vehicle and a day. The map shows the whole day's route coloured by speed, the violations as marks, speeding as road, and the stops numbered. Beside it: trips, km, driving time, idle time, stops and events, then the list of stops and of events (a click goes there). Under the map a time strip: driving / idle / parked as one line, the violations above it, the speed as a chart. **Pointing at a time moves a marker to where the vehicle was.** The strip shows the hours the vehicle was used, or the 24 hours.
  - Idle: standing two minutes or more inside a trip. Parked: between trips. A stop is pinned from 3 minutes.
- **Hotspots.** Choose a period (up to 92 days), optionally a vehicle. Every violation with a place is on the map as the mark of its kind (crowded places as discs in the colours of the kinds), the legend filters by kind, and the list names the places with the most, each with its mix.
- **Who was here.** Click the map, choose a distance (100 m to 2 km) and a range (up to 7 days): every vehicle that was within that distance, with driver, time in and out, and top speed. A click draws that trip and puts a marker where it entered.
- Server: `GET /api/v1/fleet/events-map` and `GET /api/v1/fleet/passed-through` (`backend/app/features/history_map.py`, `backend/app/area_search.py`). One company only, chosen as every list is; not open to the driver role; rate limited as reports.
- Tests: `web/tests/live_tracking.test.ts` (day pieces, stops, speed chart, hotspots), `backend/test_area_search.py`, `backend/test_history_map_contract.py`; CI draws the route, stops and area in the real map frame.

Already there before (in the Trips view's trip dialog): several trips on one map and comparing trips ("Compare"), playing a list of trips one after the other, KML export. Not done: PDF export of a day.

### Changed: each kind of violation has its own mark on the maps (dashboard)

Asked for: violations on the map were all red; make them distinguishable.

- **A shape and a colour per kind,** the same everywhere (`web/src/eventMarks.ts`): harsh braking a red stop sign, harsh acceleration a purple triangle with a double arrow, harsh cornering an amber diamond with a bend, geofence a teal hexagon, phone use a blue rounded square, speeding an orange speed sign. The shape differs as well as the colour, so it does not rely on colour.
- **Severe events** ("excessive ...", a restricted zone) are a quarter larger with a ring.
- **Speeding is road, not a pin.** On a trip's route the piece driven while speeding is drawn wide and orange (dark red when excessive) with its top speed on it. The piece is the run of route points at 95 % of the event's speed or more around the event; when the route does not show that speed there, the event keeps a pin.
- **Crowded places:** zoomed out on Live Tracking, events on top of each other become one disc split in the colours of their kinds, with their number; a click opens it.
- **The legend is the filter** (Live Tracking): it lists the kinds on the map with their counts; a click hides or shows a kind.
- The same marks are in the Events list, the vehicle panel and the Historical trip map. "Speeding for 40 s" session events are no longer pinned beside their speeding event.
- Tests: `web/tests/event_marks.test.ts`, `backend/test_web_violation_marks_contract.py`; CI draws marks, a mixed disc and a speeding stretch in the real map frames.

To know: phone use has a mark but is not on the maps yet. Those events are stored apart from trip events, without a position.

### Added: Live Tracking replay, layers, nearest vehicles, events list and wall screen (dashboard)

Asked for: proposal items 7, 8, 9, 11 and 12 (`claude/nuqati-live-tracking-redesign-proposal.md`). Item 10 (share link) is its own entry.

- **Replay (7).** The vehicle panel has two tabs, Live and History. History: pick a day, pick one of that day's trips, and it is drawn on the map with a blue arrow that replays it. Play / pause, a slider, speed 10x to 120x, and the time and speed at the arrow. "Open Historical Tracking" still leads to the full page.
- **Layers (8).** "Plates always" and, when the map provider's key is set, "Satellite" (satellite with road names). Geofences and events were already there. Traffic is not included: it needs a paid traffic provider.
- **Nearest (9).** Press Nearest, click the map: a pin is placed, the vehicle list is put in order of distance and each row shows the distance. Clear removes it. Straight-line distance; typing an address is not included (it needs an address service the dashboard is not allowed to call today).
- **Events list (11).** The list beside the map has two views, Vehicles and Events. Events shows the last 30 minutes, newest first; a click selects the vehicle and takes the map to the place.
- **Wall screen (12).** A button puts the page in the browser's full screen for an operations-room display: plates always shown, and with no vehicle selected the map fits the whole fleet at every refresh. Esc leaves it.
- No server change. Tests: `web/tests/live_tracking.test.ts` (10 cases), `backend/test_web_live_tracking_extras_contract.py`; CI draws the replay arrow and the pin in the real map frame.

### Added: Live Tracking vehicle panel, follow and trail (dashboard)

Asked for: proposal items 5 and 6 (`claude/nuqati-live-tracking-redesign-proposal.md`).

- **Vehicle panel.** Choosing a vehicle (a row or a marker) opens a panel beside the map: plate, status, driver, speed, age of the position, place (its geofence, or a link that opens the point in Google Maps), today's trips on a 24-hour line with the total trips, km and driving time, the list of today's trips, and the latest events of its trip.
- **Actions in the panel:** Follow, Trail, History (opens Historical Tracking for this vehicle), Message (opens Messages), and request position for the roles that could already do it.
- **Trail.** The route of the vehicle's running trip (or its last trip of today) is drawn behind it, coloured by speed (0-40, 40-80, 80-120, 120+ km/h), with the start point and a pin for each event. On by default; the Trail button hides it.
- **Follow.** The map keeps the vehicle in the middle at every update. Moving the map by hand, choosing another vehicle or closing the panel ends it.
- The marker's text popup is replaced by the panel; hovering a marker shows plate, status, speed and driver.
- No server change: the panel uses the existing trip search and trip route endpoints. The route is re-read at each refresh only for the selected vehicle and only while its trip is running.
- New: `web/src/LiveVehiclePanel.tsx`, `web/src/liveTrackingUi.ts`. Tests: `web/tests/live_tracking.test.ts`, `backend/test_web_live_vehicle_panel_contract.py`; CI draws a trail in the real map frame.

To know: "Message" opens the Messages page; it does not yet pre-select the driver. The place is a geofence name or a map link, not a street address (that needs an address service).

### Changed: Live Tracking is map first (dashboard)

Asked for: redesign Live Tracking after the leading tracking platforms (proposal items 1 to 4, `claude/nuqati-live-tracking-redesign-proposal.md`).

- **Map first.** The map fills the height of the page. Beside it a slim vehicle list that folds away with one click. The table "Driver connectivity & phone upload queues" and "Configure active event types" moved to a **Phones** view of the same page.
- **Counts are the filters.** All / Moving / Stopped / Offline replace the four tiles, the motion bar and the "Jump to vehicle" list. One search box, one sort (moving first, last update, plate).
- **Vehicle rows** show status, plate, class, speed, driver, geofence and how old the position is ("12 s", "4 min"). A red number marks a driver with active events in the last 30 minutes. A click selects the vehicle on the map; a click on a map marker selects the row.
- **Markers:** a moving vehicle is an arrow pointing where it is going, a stopped one an amber dot, offline grey. Plates appear when zoomed in. Zoomed out, vehicles on top of each other become one bubble with their number (and how many are moving); a click opens it.
- **The map stays alive.** It is created once and only told what changed: zoom and position are kept, popups stay open, vehicles glide to the new position. Before, the whole map was rebuilt at every refresh.
- **Refresh every 10 s** (20 s for more than 60 vehicles; it was 30 s), paused while the browser tab is hidden. A small "Updated 4 s ago" light replaces the large button; the round button refreshes now.
- New: `web/src/LiveFleetMap.tsx`, `web/src/live-tracking.css`. Tests: `backend/test_web_live_tracking_contract.py`; CI opens the new map frame in Chrome (2 vehicles, geofences, events, a bubble of two).

To know: the direction arrow is worked out from two positions in a row, so a moving vehicle is a green dot until its second update. "Time in this status" is not shown: the server does not record it yet; the row shows the age of the position instead.

### Added: the phone's motion sensors as a second witness for harsh events (off by default)

Asked for: reduce false triggers (review item 7).

- New company setting on the Configuration page, next to the cornering values: **Confirm harsh events with the phone's motion sensors**. Off until you turn it on.
- When on, the iPhone and Android recorders read the accelerometer during a trip (10 readings a second). A harsh braking, acceleration or cornering event that the GPS rule raised is dropped when the sensors felt less than half of the limit in the four seconds before it.
- What "felt" means: gravity is removed, only the horizontal part is kept (so the way the phone is mounted does not matter), it is averaged per second (so road vibration cancels), and the strongest second counts.
- The sensors can only drop an event, never add one. If they give nothing (no sensor, the system paused them), the GPS decides alone, as before.
- The sensors stop when the trip ends. The iPhone app gains the usage text `NSMotionUsageDescription`.
- Tests: `backend/test_harsh_events_motion_witness_contract.py` (source checks). **Not tried on a phone**: this is why it is off by default. Try it on one company's vehicles first.

### Changed: the server confirms harsh events from the trip's own GPS points

Asked for: reduce false triggers (review items 4, 5 and 6; the phones' part is the entry below).

- **The server's own harsh braking and acceleration** use the phones' rule (`backend/app/harsh_events.py`): the speed change over about two seconds of the trip's points, one jump refused, the faster end at 15 km/h or more, both ends within 20 m. Before, it compared the same two readings the phone had used and called that a confirmation.
- **A phone's braking or acceleration event is now checked.** It is recorded only when a window of the trip's points that ends within 2 s of the event shows at least four fifths of the limit. Otherwise the server answers `recorded: false, reason: NOT_CONFIRMED_BY_GPS` and the phone stops sending it. Before, any GPS point within 5 s was enough. Phones that are not updated yet are checked the same way.
- **Cornering on the server:** each of the two legs that give the heading must be 15 m and twice the worst accuracy (was 8 m), and the turn must be 18 degrees a second or more (there was no minimum).
- **One wait of 15 s per harsh incident**, harsh and severe together (was 30 s per exact kind).
- **New defaults for cornering: 4.0 m/s2 from 25 km/h** (were 3.5 from 20). Only companies that never saved these values change; saved values are untouched.
- No extra database read per GPS point: the window and cornering share one read of the trip's newest points.
- Tests: `backend/test_harsh_events.py` (the rule, no database), `backend/test_harsh_events_server_contract.py`.

To know: events already recorded are not re-judged. Counts of harsh events will drop from the day this is deployed, so a month that spans the change is not comparable half to half.

### Changed: fewer false harsh braking, acceleration and cornering events (driver app, iPhone and Android)

Asked for: reduce false triggers (review `claude/nuqati-harsh-events-review.md`, items 1, 2, 3, 5 and 6; the server's part and the motion sensors follow in their own pull requests).

- **Judged over about two seconds, not one pair of GPS readings.** The speed change is measured from the newest good reading that is at least 1.8 s old (at most 4.5 s). When the window holds two or more steps, a change that is really one jump (one step carries more than four fifths of it, or a step goes the other way) is not an event. One wrong reading under a bridge or leaving a tunnel no longer counts.
- **iPhone asks for the same GPS quality as Android** for these events: position within 15 m, speed within 2.5 m/s, course within 20 degrees for cornering. The trip itself is still recorded from readings up to 30 m.
- **Only while really driving:** 10 s at 7 km/h or more (a stop of up to 20 s does not end it), and the faster end of the window at 15 km/h or more. Nothing fires while creeping, parking or in the first seconds of a trip.
- **Cornering on iPhone** is judged over the same window instead of two course readings. Cornering on Android keeps its rule and gains the "really driving" condition.
- **One wait everywhere: 15 s** per kind of incident (was 8 s on iPhone, per exact kind, and 12 s on Android). Harsh and severe braking of one stop are one event on iPhone too.
- When the phone has no company values yet, cornering uses 4.0 m/s2 from 25 km/h (was 3.5 from 20). Saved company values are untouched.

To know: a real hard stop shorter than about 2 s can now be missed, and the first event of a hard stop arrives up to 1 s later on iPhone. Not road-tested here.

### Added: "Phone use" count on My points (driver app, iPhone and Android)

Asked for: show how many times the phone was used for a call or video call, in the empty place next to the five event tiles.

- A sixth tile, **Phone use**, completes the grid on My points during a trip. It counts each time the driver was warned for a call (iPhone) or a video call (Android) while driving in this trip.
- It follows the warning's own rules: above the company's speed value, in use for at least 5 seconds, and at most one warning every 5 minutes, so one long call counts once every 5 minutes.
- The count is saved with the other trip counts (it survives closing the app during the trip) and starts at 0 with each trip. It does not change the trip points.
- Tests: `backend/test_driver_phone_use_count_contract.py`; the layout tests now run the grid with six tiles in English, Arabic and Urdu.

### Added: change log (what changed in the database, and who changed it)

Asked for: an audit log of what changed and who changed it, for each table, documented. Reference: `docs/CHANGE_LOG.md`.

- **What is recorded:** every added, changed or removed row of the 33 tables that hold data people enter or decide (companies, users, drivers, vehicles, maintenance, odometer, service records, handovers, settings, subscriptions, messages, recognition, workshop requests). A change lists only the columns that changed, with the value before and after.
- **Who:** the signed-in account (name and role at that moment). A change made with nobody signed in (a background job, a migration, a person working directly in the database) is recorded with the database role.
- **How:** database triggers (migration `0017`), so a change is recorded whichever way it is made; no endpoint can forget. The API states the account for each transaction (`backend/app/change_log.py`). A table added later is attached automatically after each migration run.
- **Not recorded:** 30 tables of machine data from phones and trackers (GPS points, trips, driving events, heartbeats), the audit trails themselves, and sign-in secrets and tokens. Each is listed with its reason in the document.
- **Hidden:** passwords, tokens, secrets and coordinates are stored as `[hidden]`; photos and other long values as their length.
- **Append-only:** the database refuses to change or delete log rows. Two procedures may remove rows: retention (proposed 24 months, not automatic yet) and the permanent deletion of a company, which also removes that company's history.
- **Reading:** a new dashboard page, Administration > **Change Log**, for Super Admins and company admins (filters, search, before and after of every field), and `GET /api/v1/change-log`. A company admin sees their own company; a Super Admin the company selected in the top bar plus platform changes.
- It starts when the migration is applied; earlier changes are not in it.
- Tests: `backend/test_change_log_postgres.py` (on PostgreSQL, through the API and with plain SQL), `backend/test_change_log_contract.py` (keeps the document's lists equal to the code), `web/tests/change_log.test.ts`. The SQL was also run on a local PostgreSQL 16.

### Fixed: a Super Admin saw other companies' vehicles and drivers while working in one company

Reported: with one company selected in the top bar, vehicles of other companies still appeared, especially in Maintenance. Company accounts were not affected: the server has always limited them to their own company. A Super Admin belongs to no company, so the server returned every company's rows and each dashboard page had to filter them itself; several did not (the maintenance vehicle list, service reminders, odometer readings, driver identities, privacy audit, heartbeats, workshop requests and others).

- **Server:** the dashboard now names the company it is working in on every request (`X-Nuqati-Company`: a company id, or `none`). For a Super Admin every list is limited to it; `none` returns nothing. The header is ignored for every other role, so it cannot widen a company account. The 23 list endpoints that used to return every company follow the rule through four helpers in `backend/app/auth.py`; endpoints that already required a company now use the working company when none is named.
- **Dashboard:** the header is added in one place to every API call (`web/src/companyScope.ts`), so no page or export can forget it. Changing the company starts the dashboard again from empty (the open page is kept), so nothing of the previous company stays on screen. With no company chosen, every company page shows "Select a company"; only Companies, Users, Subscription, Branding and My Account open.
- **Not limited by the selection:** the list of companies, the platform's own accounts in Users, Subscription, and the platform security audit log.
- Tests: `backend/test_company_isolation_postgres.py` (two companies on PostgreSQL: one company's rows, nothing for "none", no effect for a company admin, bad values refused), `backend/test_company_isolation_contract.py` (also fails when a new endpoint tests for the Super Admin role by hand). The dashboard was run in Chrome against a fake server that follows the rule: 16 checks.

### Changed: one look for every dashboard page (item 4 of the dashboard redesign)

The model is Historical Tracking. New `web/src/nuqati-system.css` (loaded last, scoped to the signed-in dashboard) makes the shared building blocks the same on every page:

- **Cards:** one surface, radius and padding. Historical Tracking, Live Tracking, Configuration and Geofence Location no longer sit inside an outer card: a page is a column of cards.
- **Page title once:** the title is in the top bar, so the second copy inside the page is removed (Historical Tracking, Live Tracking, Maintenance, Privacy Audit, Workshop Requests, App Diagnostics, Configuration, Geofence Location). Their buttons stay, on one line.
- **Section tabs:** Maintenance, Privacy Audit, Workshop Requests, App Diagnostics and Configuration used large numbered tiles; they are now one row of pill tabs, like the status tabs of Historical Tracking.
- **Number tiles, filter bars, inputs and buttons:** one size (40 px controls, 13 px text), one tile style on Overview, Live Tracking, Historical Tracking and Reports.
- **Tables:** one header style (small capitals), 44 px rows instead of up to 61 px, one hover colour.
- **Empty states:** one dashed box with centred text.
- The sign-in screen, the public certificate page and printed certificates are not touched. The three older theme files still hold each page's layout; they are not merged into one file yet, because pruning them blind could break a page. Each page's old rules can be removed when that page is redesigned.
- Checked by running the real dashboard in Chrome with fake data (English, Arabic with the folded menu, phone width). Tests: `backend/test_web_one_style_contract.py`.

### Changed: dashboard word diet (item 3 of the dashboard redesign)

- **Removed:** the sentence under page and section titles ("Explore journeys, replay GPS routes…", "Click a vehicle to open its complete editor…"), helper lines in search and filter bars, the caption under each number on Live Tracking and Historical Tracking, the small-caps line above in-page titles ("FLEET JOURNEYS", "NUQATI / FLEET SAFETY", "01 / EVENTS"), section subtitles in the company, driver, user and vehicle editors, and "Dark blue · Lime green" in the footer.
- **Kept behind an ⓘ** (new `web/src/InfoTip.tsx`; opens on hover, keyboard focus or tap, and stays inside the window): 27 notes that explain a number or a status, for example that a stale heartbeat does not mean tracking stopped, that camera-busy is not proof of a video call, that locations are the last reported GPS fix, and the UTC and 1,000-trip limits. The four "★ More details" blocks use the same ⓘ.
- **Left as they are:** short form hints that prevent a mistake (password length, file limits), empty-state and loading messages, the Subscription notes, and the Overview banner (replaced by item 10). Table headings were not reworded.
- Tests: `backend/test_web_word_diet_contract.py`; the ⓘ is driven in Chrome (`web/scripts/ui-harness.jsx`).

### Changed: dashboard slim shell (item 1 of the dashboard redesign)

Approved from `claude/nuqati-dashboard-redesign-proposal.md` (Project docs), items 1, 3 and 4; this is item 1.

- **Side menu:** the emoji icons stay (owner's choice); quieter group titles, and a **Fold menu** button at the bottom that turns the menu into a strip of the emoji icons (each page keeps its name on hover and for screen readers). The choice is remembered on that computer. A phone keeps the full menu. The "Production" label is gone.
- **Top bar:** one slim line with the page icon and title, the company (super admin: the selector; others: the name), a round **Refresh** button and one **account menu** under the user's name: My account, Tour, language, Log out. The line "Driver Performance Platform" above every title is removed, and the role is shown in words ("Super admin") instead of the code (`super_admin`).
- The tour's steps point at the account menu and mention the fold button.
- Nothing else changes: the same 20 pages, roles and functions. New files: `web/src/AccountMenu.tsx`, `web/src/nuqati-shell.css` (loaded last). Tests: `backend/test_web_slim_shell_contract.py`; the account menu is driven in Chrome (`web/scripts/ui-harness.jsx`: opening, keyboard, staying inside the window on desktop and phone).
### Fixed: TestFlight release refused with "maximum number of certificates"

Release run 18 failed while signing. Every run starts on a new Mac, so Xcode had made a new signing certificate ("Created via API") on each of the 17 runs before, and Apple refused one more. A new step before signing (`ops/ios/revoke_ci_certificates.py`, through the App Store Connect API key) revokes those throwaway certificates: only ones named "Created via API" and older than two hours, never a certificate a person made. If it cannot reach Apple it only warns, and a refused archive now explains how to revoke them by hand. Tests: `backend/test_ios_revoke_certificates.py` (selection, the ES256 token checked with openssl, the workflow order).

### Changed: new card design for Periodic maintenance, Vehicle handover, My awards and Messages (driver app, iPhone and Android)

Asked for: a more comfortable, more compact layout with modern, professional cards and better graphics on these four screens.

- **One card style** (`driver_app/nuqati_adaptive.dart`): a soft navy gradient, rounded corners, a hairline border and a faint shadow. There is less padding and smaller type for secondary lines, so more fits on the screen; touch targets stay at least 44 dp. New shared pieces: `NuqatiCard`, `NuqatiIconBadge`, `NuqatiSectionTitle`, `NuqatiStepStrip`, `NuqatiCarPainter`. Banners, chips, reminder rows, step headers, photo tiles, toggle chips and the bottom bar are restyled.
- **Vehicle card:** the plate is drawn as a white number plate with a blue band, over a drawn car and a lime glow; the odometer is shown in a small pill.
- **Periodic maintenance:** section titles with icons and counts; reminders with a coloured badge and a slimmer bar; gradient lime tiles for a new battery or new tyres; compact history cards with lime buttons.
- **Vehicle handover:** a header shows "Receiving / Returning the vehicle" with a key or return icon and one bar per step that turns lime as steps are done. Finished steps get a lime border. The inputs are compact, and the odometer field has an icon. The photo hint now says the photos stay on the phone if the connection drops (since #110).
- **My awards:** a drawn gold trophy at the top with the number of awards. Each award is a medal on ribbons in its metal (gold, silver, bronze, teal), and the certificate number sits in a small ticket box. Honour-roll lines are compact with a metal rank badge, and the driver's own line is tinted lime. The hide-my-name switch has an icon.
- **Messages:** each category has its own picture and colour (megaphone, tag, calendar, trophy). A lime strip shows the unread count. New messages have a "New" pill and a lime border, meetings show their time in a pill, and the empty inbox shows a picture.
- Nothing changes in what is sent to the server or stored on the phone; every key used by the tests and the tour is kept. Tests: `backend/test_driver_cards_redesign_contract.py`; new widget tests in the handover, awards and inbox tests.

### Changed: an unfinished vehicle handover is kept and resumed; Face ID is for signing in only

Asked for: when receiving or returning a vehicle, if the internet drops or the app closes while the driver takes the photos, keep the photos and let him continue where he stopped instead of starting again; Face ID only to sign in (first sign-in, after signing out), and while signed in the app opens by itself.

- **Handover draft** (`driver_app/vehicle_handover.dart`): the photos and answers (vehicle, odometer, engine, interior, warnings, missing items, damage, notes) are saved on the phone after every change, in one private folder per driver (`handover_drafts/<company>_<driver>` in the app's data folder). A dropped connection, a failed or timed-out send, or a closed app keeps them; opening **Vehicle handover** again brings them back ("Continuing where you stopped: N photos kept") and scrolls to the next step. Messages about a lost connection now say the progress is saved, instead of "nothing was saved". The draft is deleted when the server has the handover, after 7 days, when it no longer fits (other direction, other assignment, waiting for approval, vehicle no longer offered), or with **Start over** (asks first). Sending still needs internet, each photo is still checked against the server, the camera's temporary file is still deleted at once, and the confirmation box has to be ticked again.
- **Face ID / fingerprint:** no lock any more when opening the app or coming back to it: while signed in, the app opens by itself. It is used on the sign-in screen only, and now also after signing out (it was removed by sign-out before). Turning it off in Settings, a refused password or a fresh install removes the kept password.
- Tests: `backend/test_driver_handover_draft_contract.py` (draft source), the handover widget test now checks that a dropped connection keeps the photo, and the Face ID, tour and redesign checks follow the new rules.

### Changed: camera use while driving is always watched, at the company's speed; Privacy Mode moved to Settings

Asked for: remove the on/off switch of the camera activity warning; always record on the system when the driver's speed is above a value the administrator can change, and at the same time tell the driver not to use video calls while driving; move Privacy Mode from My points to Settings, in place of the camera switch.

- **No switch any more:** the camera watch is always on (an opt-out saved by an older version is ignored).
- **The company's speed:** **Configuration > Camera use (video call) warning above (km/h)**, default 30, 5 to 120 (`camera_use_speed_kmh` in the company's phase 4 settings, sent to the phones with the driving policy; no database change).
- **The driver is warned:** "Do not use video calls while driving. It is dangerous." (English, Arabic, Urdu), as a notification even when coaching notifications are muted, at most once every 5 minutes.
- **Always recorded:** each observation is kept on the phone (`camera_observation_queue`) until the server has it, so one made without internet arrives later; it appears in the existing safety observations list. The server accepts any speed from 5 km/h (it was fixed at 30).
- **Privacy Mode** is now a switch in **Settings** (where the camera switch was) with the same rules: a request your manager approves, not during a trip; a dialog explains when it cannot be changed. The panel on My points is gone. The app tour mentions it.
- **What detects it:** Android reports when another app opens a camera (it does not say whether it is a video call). **iPhone:** Apple gives apps no way to see that another app uses the camera, so the iPhone watches for **any call in progress** (phone, FaceTime, WhatsApp and every app using CallKit; no permission, nothing about the call is read) and records it as "Call while driving (iPhone)"; it cannot tell a voice call from a video call, so hands-free voice calls count too (the owner's choice). Its warning says "Do not use calls or video calls while driving".
- **Fixed:** the check never ran on a phone before. It was only called from a GPS stream the app does not use on Android and iPhone (the native recorder owns GPS there); it now runs from the 2-second trip status both phones use.
- Tests: `backend/test_driver_camera_use_contract.py` (app source); `test_driver_settings_layout_contract.py` updated.

### Added: "Keep me signed in" on the dashboard

Asked for: the dashboard should remember the sign-in so it opens at once, but ask for the password again after a while, the way it is usually done.

- **Sign-in screen:** a **Keep me signed in on this computer** box (ticked by default, with a note to leave it unticked on shared computers). The browser's own password manager can also save the email and password (the fields were already marked for it).
- **How long:** up to 30 days after the password sign-in; it ends after 7 days without use, and at once on **Sign out** (on every computer), a password change, a reset or deactivation of the account. Without the box, nothing is kept: closing the browser ends the sign-in, as before.
- **How:** a signed token in a cookie the page's scripts cannot read (HttpOnly), sent only over HTTPS, only from the dashboard's own site (SameSite=Strict) and only to `/api/v1/auth/web` (`backend/app/auth.py`). `POST /api/v1/auth/web/refresh` (needs the dashboard's own header) trades it for a new 8-hour access token and a renewed cookie. With two-step sign-in, the choice is carried to the code step. Drivers are not affected (their phone has its own session).
- The dashboard asks for it when it opens ("Opening your dashboard…"), and when a request is refused after the 8 hours it gets a fresh access token once and retries.
- Tests: PostgreSQL (`backend/test_class_thresholds_postgres.py`): cookie flags and 7-day life, dashboard-only header, opening without a password, sign-out ends it and removes it, no cookie without the box (an older one is removed), the 30-day end and a password change end it. `test_security_guards.py`: the refresh route is in the reviewed list of routes without a login.
### Added: how long each vehicle stays inside each geofence

Asked for: when a vehicle enters a geofence, record the period it is inside until it leaves.

- **Visits** (`backend/app/geofence_visits.py`, table `geofence_visits`, revision `0016`): a visit opens at the first GPS point inside a zone and closes at the first point outside it (accuracy 25 m or better, the same gate as the entry and exit events). Kept per vehicle, not per trip: a vehicle parked inside overnight is one visit, closed by the first point outside on a later trip. Leaving and coming back within 2 minutes keeps the same visit, so GPS wobble at the edge does not split a stay. A visit that begins with a trip's first point is marked, because the vehicle may have been inside before (shown as "at least"). Recorded whether or not the entry and exit events are switched on; zones limited to some vehicles apply to those only.
- **Dashboard, Geofence page:** a **Time inside geofences** table (zone, vehicle, driver, entered, left or "Still inside", time inside) for the last 1, 7, 30 or 92 days. Route `GET /api/v1/fleet/geofence-visits` (same roles as the geofence settings; each company sees its own).
- Rows go with their company and vehicle; a deleted driver leaves the visit without a name. CI migration pins moved to `0016` (probes `0017`).
- Tests: PostgreSQL (`backend/test_class_thresholds_postgres.py`): one stay with a wobble is one visit with the right times, a trip that begins inside opens a marked visit that stays open, the report and its company scope; `web/tests/geofence_visits.test.ts` (how the time reads).
- Stacked on the root-account PR (its database revision comes first; merge that PR first).

### Added: a root account above the Super Admins, and Super Admins are visible in Users & Access

Asked for: a user changed to Super Admin disappeared from the users list; the owner wants a root account above the Super Admins that sees everyone, including Super Admins, and can change their roles.

- **Why they disappeared:** the users page only listed users of the company selected in the top bar, and a Super Admin belongs to no company, so Super Admins (and workshop staff) were never shown at all. **Users & Access** now has a **Platform administrators** view for Super Admins: the root, the Super Admins and the workshop staff.
- **Root account** (`users.is_root`, revision `0015`, at most one by a unique index): only the root creates, promotes, demotes, edits, deactivates, deletes or resets the two-step sign-in of a Super Admin (`backend/app/root_account.py`). Nobody changes the root's role, company or access, deactivates, deletes or resets it from the dashboard; the root may rename itself. The dashboard shows a **Root** badge and locks the root's role.
- Set on the server only: `python -m app.make_root <email>` (an active Super Admin; running it with another email moves the root; audit `user.root_assigned`). Until a root is set, Super Admins keep their present powers, so nobody is locked out. `docs/OPERATIONS.md` section 18.
- Tests: PostgreSQL (`backend/test_class_thresholds_postgres.py`): without a root, Super Admins see and promote as before; with one, a Super Admin is refused on every Super Admin and root action but still manages company users, the root does all of it, keeps its own role, may delete a Super Admin, and moving the root leaves exactly one. CI migration pins moved to `0015` (probes `0016`).
### Added: a tour in the driver app (iPhone and Android)

Asked for: a tour in the iOS and Android apps, like the dashboard's.

- Six short cards (`driver_app/nuqati_tour.dart`): welcome, your points, trips record themselves, the Driving page and the GPS sign, the vehicle shortcuts (pull down), Settings. English, Arabic and Urdu (right to left for both), with Next, Back and Skip.
- Shown once per driver on a phone: after the first sign-in (after the Face ID / fingerprint offer, not on top of it), or the next time a driver who is already signed in opens the app (never over the lock screen). **Settings > App tour** replays it.
- The new file is copied and analysed by every build. Tests: `backend/test_driver_app_tour_contract.py` (app source).
- Stacked on the error-messages PR (merge that first).

### Changed: the driver app explains problems in plain words, with a "No internet" banner

Asked for: deal with every kind of error in the apps; without internet show "No internet" inside the app in a modern way; signing out during a trip should be refused with a clear, modern message.

- **No internet banner:** any request that fails for lack of a connection (no network, DNS, refused, cut, TLS) shows a banner at the top: "No internet connection. Trips keep recording and upload when you are back online", with **Retry**. While it is up the app checks every 15 seconds; as soon as the server answers, the banner goes and waiting trips start uploading.
- **Plain messages:** the nine places that showed raw exception text (for example "Start failed: SocketException: Failed host lookup ...") now show one sentence in English, Arabic or Urdu: no internet, the server is slow, the server has a problem, too many attempts, or the server's own reason.
- **Signing out during a trip:** a dialog ("Trip in progress: you can sign out after this trip ends; it ends by itself after a few minutes parked") instead of a line of text at the bottom of the screen.
- Tests: `backend/test_driver_friendly_errors_contract.py` (app source; also fails if a raw exception text comes back).
- Stacked on the Face ID / fingerprint PR (merge that first).

### Added: Remember me on by default, and Face ID / fingerprint in the driver app

Asked for: save the credentials so the app signs in by itself on iPhone and Android, and sign in with Face ID on iPhone or a fingerprint / face on Android.

- **Remember me** is ticked by default (the saved sign-in already opened the app straight to the home screen) and the Iqama number is remembered on the sign-in screen.
- **Face ID / Touch ID / fingerprint** (`driver_app/nuqati_biometric.dart`, plugin `local_auth`), offered once after a successful sign-in and switchable in **Settings**:
  - opening the app with a saved sign-in shows a lock screen until Face ID, the fingerprint or the phone passcode succeeds, and again after 5 minutes in the background. Trip recording carries on underneath.
  - after the session ended (signed out from the dashboard, expired), the sign-in screen offers **Sign in with Face ID / fingerprint**: it fills the Iqama and password kept in the phone's secure store (Keychain / Android keystore). A refused password is forgotten.
  - **Sign out** on purpose forgets the kept password and Iqama, so the next driver of a shared phone cannot use them with their own face or finger. A fresh install forgets them too. A password changed in the app is kept current.
- Platforms: Android uses `FlutterFragmentActivity` (needed by the plugin) and offers it on Android 9 and newer (older versions would need an AppCompat theme); iOS has the Face ID usage text (`ops/ios/prepare_ios_project.py`). The new file is copied and analysed by every build.
- Tests: `backend/test_driver_biometric_contract.py` (app source); Settings now has three switches (`test_driver_settings_layout_contract.py`).
- Stacked on the session-ended fix (merge that PR first).

### Fixed: a driver signed out from the dashboard is signed out on the phone too

Asked for: when a driver is signed out from the dashboard, the app should tell him and sign him out so he can sign in again (case: driver 2007008001, whose sign-in had ended, stayed signed in on the app and could not sign out, even after deleting and reinstalling it).

- **Cause:** the app had no handling for "this sign-in is no longer valid". After the dashboard released the phone (or the sign-in expired), every request was refused, the app stayed on the home screen with its saved sign-in, and **Sign out** was refused by the server too, which the app showed as "Logout requires an internet connection". On an iPhone the saved sign-in lives in the Keychain, which survives deleting the app, so a reinstall came back in the same state.
- **Now:** any request refused with "session ended" (outside the sign-in screens) shows **"You have been signed out"** once, in English, Arabic or Urdu, clears the sign-in and returns to the sign-in screen. Trips recorded on the phone are kept and upload after the next sign-in.
- **Sign out** finishes when the server has already ended the session, instead of refusing; other failures say "could not be completed right now" instead of always blaming the internet.
- **Fresh install:** when the app's own database is missing (it is deleted with the app), a sign-in left in the Keychain is forgotten. An app update keeps the database, so nobody is signed out by an update.
- Tests: `backend/test_driver_session_ended_contract.py` (app source).
- For driver 2007008001 today: after this version is installed, opening the app shows the message and the sign-in screen. Until then, on Android "Clear storage" in the app's settings works; on iPhone nothing short of the update clears it.

### Changed: an iPhone sends half as many GPS points to the server

Asked for: make the system lighter so more drivers can work without the server slowing down.

- The iPhone records about one GPS point a second, Android one every two seconds, and every point costs the server about 8 to 12 database queries and a commit. Since the distance rule counts from the last counted point (anchor), the distance no longer depends on how often points arrive, so the iPhone now sends **one point every two seconds, like Android** (`nuqatiImportIOSRecords`, `driver_app/main.dart`).
- A point with notable acceleration or braking (1 m/s2 or more, the lowest harsh threshold a company can set) always goes up, **with the point just before it**, because the server confirms a harsh event by comparing the two. The phone's own safety events go up exactly as before, and every point stays in the phone's own record.
- In a simulation of city driving about 58 % of iPhone points still go up (was 100 %); one server process then carries roughly 240 to 300 driving iPhones instead of 140 to 170 (from the CI load test: 140 to 170 points a second).
- Android is unchanged.
- Tests: `backend/test_driver_iphone_lighter_upload_contract.py` (app source).
- Not proven here: on a real iPhone. Check after release: an iPhone trip's points on the dashboard map about every 2 seconds, the trip km close to the car's trip meter, and a hard braking still shows as an event.
### Changed: returning the car or signing out no longer waits for trips to upload

Asked for: a driver who returns the car or signs out should not wait until all trips are uploaded; the upload should go on afterwards, so no time is lost between drivers.

- **Before:** the app refused a vehicle return while any recorded trip was not fully uploaded, the server refused it while a trip was still open there (also one that had ended on the phone and was only uploading), trips recorded on a previous car were skipped for good ("requires review"), and signing out removed the sign-in, so queued trips waited until that driver signed in again on that phone.
- **Car return:** only a trip still being driven holds the car. The phone tells the server which trips have ended (`POST /api/v1/mobile/trips/{id}/ended`, new column `trips.device_ended_at`, revision `0014`); such a trip stays open until its last point arrives (distance and odometer unchanged) but no longer blocks the return or the next driver.
- **Trips from the previous car:** `trips/start` accepts a trip recorded on a car the driver has since handed back when the handover records show the driver had it at the trip's start (15 minutes either side); the km go to that car. Without a handover record (a car assigned only from the dashboard) it still needs manual review, and the app now keeps that trip and goes on with the others instead of stopping.
- **Sign-out:** with trips left, the phone asks for an **upload pass** (`driver-logout` with `keep_uploading`). It is not a session: the normal sign-in check refuses it, it works only on the trip upload routes (start, sample, samples, safety-event, ended, finish) and only for trips that began before it was issued (2 minutes clock tolerance), it lasts 14 days, and it stops at once when the account is disabled or its sign-in is reset (`auth_version`). Audit entry `auth.driver_upload_pass_issued`. The phone keeps it in the secure store, uploads that driver's trips with it (after the signed-in driver's own), forgets it when they are all sent or when it is refused, and keeps uploading while signed out.
- Unchanged: a trip still being driven still stops the sign-out and the handover; offline sign-out is still refused; nothing on the phone is deleted.
- Tests: PostgreSQL (`backend/test_class_thresholds_postgres.py`): old-car trip accepted for that car, refused without a record and after the return; ended trip no longer holds the car; sign-out pass uploads and finishes an earlier trip and moves the odometer, is not a session, refuses a later trip, stops after a sign-in reset; no pass without trips. App source: `backend/test_driver_keep_uploading_contract.py`. Route guards updated (`test_security_guards.py`, `test_rate_limits.py`), CI migration pins moved to `0014` (probes `0015`).
- Not proven here: on real phones. Test: drive, hand the car back right after parking with the phone offline, sign out, reconnect: the trip should appear on the dashboard for the returned car, and the next driver can receive the car at once.
### Changed: handover photos and invoice pictures are stored much smaller

Asked for: compress the photos of a vehicle receipt or return, and keep battery and tyre invoices small.

- **The server shrinks every picture before storing it** (`backend/app/image_shrink.py`): upright, at most 1280 px for handover photos (quality 60) and 1600 px for invoices and warranty cards (quality 62, text stays readable), no metadata (camera model, GPS position, thumbnail), a PNG becomes a JPEG when smaller. A picture that is already small and clean is kept as it came; a picture it cannot read is kept as it came (the type and size checks before it are unchanged); PDFs are never touched. This covers every sender: the driver app, an older app version and the dashboard (which sent files under 950 KB unchanged).
- Synthetic examples (gradients, shapes and camera noise; real photos vary): a full-size 4032 x 3024 camera photo of about 2.8 MB is stored at about 35 KB as a handover photo and about 134 KB as an invoice. What today's app sends (already 1100 x 850 at quality 42) barely changes: it only loses its metadata.
- **Driver app:** invoice photos are taken at quality 55 instead of 60 (1500 px, as before), so the upload is lighter too. Handover photos were already small (1100 x 850, quality 42).
- **Pictures stored before this change:** `python -m app.shrink_stored_images` (dry run) and `--apply` shrink them once, 50 per transaction, only when the result is smaller; a second run changes nothing. `docs/OPERATIONS.md` section 17, including how to give the space back to the disk.
- Pillow (already installed for PDF reports) is now a direct requirement (`backend/requirements.in`).
- Tests: `backend/test_image_shrink.py` (size, orientation, metadata removed, small pictures kept, transparent PNG on white, unreadable pictures and PDFs kept, oversized pictures not decoded, invoice intake), `backend/test_shrink_stored_images.py` (dry run, apply, PDFs kept, second run), and a handover intake test in `backend/test_vehicle_handover.py` (a full-size photo is stored upright at 1280 px without metadata).

### Changed: an offline phone uploads its GPS backlog in seconds, so the odometer moves soon after it reconnects

Fix 2 of 3 from the trip-calculation investigation (`claude/nuqati-trip-calculation-android-vs-ios`).

- **Before:** the app sent one GPS point per request, at most 100 per sync, and a sync ran every 30-60 seconds. A trip is finished on the server (and added to the odometer) only after all its points are there, so a 30-minute offline trip (about 1800 points on an iPhone) needed 9 to 18 minutes after reconnecting, several trips much longer.
- **Server:** `POST /api/v1/mobile/trips/{id}/samples` takes up to 200 points. Each goes through the one-point endpoint's own code, unchanged (checks, receipts, distance, events, one commit each, oldest first), and the answer has one result per point with the status and body it would have got alone. Points are validated one by one, so one bad point cannot refuse the rest; a trip-level refusal (trip deleted or closed meanwhile) stops the rest, which stay on the phone. Every point needs its `sample_id`, so a batch retried after a lost answer stores nothing twice. Rate limit `gps_samples_bulk`: 40, then 1 a second (log only, like the other GPS limits).
- **App (iPhone and Android):** the sync sends batches of 200 back to back until the trip's points are all sent (up to two minutes per sync), then its events and the finish, in the same sync. Each result is handled exactly like a one-point answer before (set aside when refused, mapping repair on a missing trip, deleted on success). A server without the new endpoint (404 "Not Found" or 405) puts the phone back on one point per request until the app restarts; a refused or unreadable batch goes one point at a time.
- Tests: `backend/test_driver_bulk_gps_upload_contract.py` (app source) and a PostgreSQL test in `backend/test_class_thresholds_postgres.py` (per-point results in order, a bad point and a point without id do not stop the batch, distance as if sent one by one, a retried batch changes nothing, other driver's trip, empty and oversized batches, a finished trip keeps its distance). `docs/OPERATIONS.md` section 7 lists the new limit.
- Not proven here: timing on real phones and networks. Test: aeroplane mode for a 30-minute trip, reconnect, and time how long until the odometer changes on the dashboard (expected: well under a minute on a normal connection).

### Fixed: slow traffic counts toward the trip and the odometer, the same on iPhone and Android

Asked for: the best solution for trip kilometres on Android vs iPhone (investigation `claude/nuqati-trip-calculation-android-vs-ios`), fix 1 of 3.

- **The server measures a trip from its last counted point (the anchor)** instead of from the sample just before (`backend/app/trip_distance.py`, used by `POST /api/v1/mobile/trips/{id}/sample`). The old rule needed 5 m between two samples: at one sample a second (iPhone) that is about 18 km/h, at one every two seconds (Android) about 9 km/h, so slow traffic counted almost nothing and the same drive gave different kilometres on the two phones. Now a sample counts the whole stretch since the anchor once it is 8 m away (more for poor accuracy, at most 25 m); a closer one leaves the anchor where it is, so creeping adds up.
- **Parked GPS drift still adds nothing:** below 40 m a stretch counts only if the phone reports at least 3 km/h *and* it was covered at 1.8 km/h or more on average. Spikes, impossible speeds and gaps over 1 km are not counted (as before), samples worse than 30 m never count.
- In a simulation of 300 drives each (GPS error 3 m, slowly changing): city stop-and-go -1.5 % Android / -3.8 % iPhone before, +0.2 % / +0.5 % now; a traffic jam -46 % / -96 % before, +3 % / +4 % now; motorway unchanged; 30 minutes parked 0 m (indoors with poor GPS about 0.1 km instead of about 5.5 km before).
- **Database:** revision `0013` adds `trips.distance_anchor_id` (nullable, nothing rewritten). Trips running at the deploy start from their latest sample, kilometres already counted do not change. CI pins moved to `0013` (probe revisions `0014`).
- Unchanged: the phones, the upload, finishing (still adds the trip's kilometres to the odometer once), replays of a finished trip (history only).
- Tests: `backend/test_trip_distance.py` (slow traffic at 1 and 2 s, both phones agree, normal and fast driving, parked, drift with a wrong speed, spike, gap, poor accuracy, order) and a PostgreSQL test in `backend/test_class_thresholds_postgres.py` (slow samples through the real endpoint, parked drift and a re-sent sample add nothing, finishing moves the odometer).
- Not proven here: real roads and phones. Before relying on it: one iPhone and one Android in the same car, a city loop and a slow stretch, compared with the car's trip meter.
### Fixed: a refused production release now says why (Google Play "Precondition check failed")

A driver release started with the track `production` built and signed the bundle, then failed at *Upload the signed AAB to Google Play* with Google's plain "HTTP 400: Precondition check failed". A promotion of build 19 (live on closed testing) from *Google Play tracks* failed the same way, so it is not the bundle: Google refuses production for this app, and the answer does not say why.

- The error now explains it: on production the usual cause is a personal developer account made after 13 November 2023 that has not yet run a closed test with 12 testers opted in for 14 days in a row and applied for production access (Play Console Dashboard); the other causes are an unfinished app setup. It says to open Release > Production > Create new release in Play Console (that page names exactly what is missing), to use `alpha` meanwhile, and where the signed bundle is (the draft GitHub release). Google's status word is kept next to its message ("... (FAILED_PRECONDITION)"). Nothing changes in Play when this happens (the edit is deleted).
- Tests in `backend/test_play_upload.py` (a refused new upload and a refused promotion, both with Google's real wording); `docs/OPERATIONS.md` section 15 has the row in the failure table.

### Changed: the designs that only the iPhone had are on Android too

Asked for: "apply all designs of the iOS to the Android, any changes for design layout".

Both phones run one Flutter code base, so almost every screen was already the same (the maintenance and handover redesign, Settings, the driver card, the score ring, the page width and safe area). I went through every place where the code decided the look by platform; three designs were written for the iPhone only, and now Android has them:

- **Home: Messages, My awards and the vehicle buttons behind the pull-down.** A slim handle shows the number of unread messages; pulling the list down (or pressing the handle) shows the three entries, swiping up hides them, choosing one hides them again. Android showed three plain buttons at the top. The list listens for the pull on the home and the Settings tab on both phones.
- **The GPS sign in the driver card.** It can be tapped on Android now and says what its colour means (locked, waiting, jumping, privacy mode, location unavailable; the last one names Android's own setting, "All the time"). More important, it now follows the recorder's status (a fresh accepted fix in the last 15 seconds) like on the iPhone: on Android it was driven by a position stream that is not running there (the recorder owns the GPS), so the sign never turned green. For the same reason the app's own GPS watchdog, which would have turned the sign orange and written "GPS signal lost during trip" 20 seconds into a trip started from the app, no longer runs on Android.
- **The orange banner while the phone's power saving is on**, on every screen once signed in: "Battery Saver is on" with the way to turn it off and an *Open Settings* button that opens Android's Battery Saver page, in English, Arabic and Urdu. It cannot be dismissed and goes away when Battery Saver is turned off. Android keeps its own one-time dialog and is not asked again every ten minutes (that stays an iPhone thing).
- **Unchanged:** every iPhone screen and word (the banner without the new flag is the iPhone one); what is sent to the server; the Android recorder.
- **Not copied, because it is not a design:** the iPhone's native notification handling with the app open, the geofence banner and the Swift recorder's own notices. Android phones show notifications with the app open by themselves. There is no iPhone-style start screen to copy: iOS uses the plain template one, and Android 11 and older still show a plain screen at start (listed before, not built).
- Tests: `driver_app/test/driver_help_test.dart` (Android words in three languages, the banner and prompt, the shortcuts panel and the banner on 8 Android screens from 360x640 to a small tablet and sideways x 4 font sizes x English, Arabic and Urdu) and `backend/test_driver_android_matches_ios_contract.py` (no page decides its layout by platform, the GPS sign and watchdog, the power-saving banner; mutation-checked against the old sources); two older contract tests that pinned "Android unchanged" were updated.
- Not proven here (no Flutter in this workspace): how it looks and feels on real Android phones, and that the GPS sign turns green on a real trip. CI compiles and renders it; the first Android build tells.

### Changed: Google Play releases go to closed testing, and a tested build can move to production without a rebuild

Asked for: "for closed testing, not internal, to move to production".

- **Closed testing is now the default.** Both Android release workflows (driver and manager) upload to the `alpha` track, which is Google Play's default **closed testing** track, instead of `internal`. The choice list starts with it (`alpha`, `internal`, `beta`, `production`, `skip`). A new optional input `custom_track` takes the exact name of a closed testing track you made yourself; it wins over the list.
- **New workflow "Google Play tracks (show, promote to production)".** `show` lists every track with its version code and state and changes nothing (it opens an edit only to read and deletes it). `promote` puts the live release of one track (default `alpha`) on another (default `production`): the same bundle and version code the testers already have, no build. Production still gets a **draft** that a person rolls out in Play Console; `roll_out_now` makes it live at once. It does nothing when the build is already there, refuses a source that has only a draft, and says so when Google refuses production because the account has not got production access yet (new personal accounts need a closed test first).
- **`ops/android/play_upload.py`:** `--list-tracks`, `--promote-from TRACK`, `--track` now defaults to `alpha` and accepts a custom closed-track name (letters, digits, space, dot, dash, underscore; at most 60; quoted in the address, so a name cannot change which address is called); `--aab` is needed only to upload. Listing or promoting without the secret is an error (uploading without it still skips quietly, as before). An unknown track name gets a hint that points to `show`.
- Tests: `backend/test_play_upload.py` (default track, custom names, listing, promoting, draft-only source, already-there, newest live release, production-access hint, usage errors) and `backend/test_play_upload_contract.py` (new defaults, the new workflow reads everything from the environment and can only read the repository). `docs/OPERATIONS.md` section 15 describes both.
- Not proven here: what Google does with the real account (which tracks exist, whether production access is granted); the first run of "Google Play tracks" with `show` tells.

### Changed: the Periodic maintenance and Vehicle handover screens redesigned for drivers

Asked for after screenshots of both screens (English and Arabic): long, plain stacks of boxes and buttons; the handover form was one very long list of identical outlined buttons.

- **Shared building blocks** (`driver_app/nuqati_adaptive.dart`): one colour for one meaning on every screen (green fine, amber soon, red now, blue for information) as `NuqatiLevel`; `NuqatiStatusBanner` (one answer at a glance), `NuqatiVehicleCard` (the plate in a plate-shaped frame, always left to right, the model, the odometer), `NuqatiChip`, `NuqatiReminderRow` (name, status, progress bar, what is left), `NuqatiStepHeader`, `NuqatiPhotoTile` / `NuqatiPhotoGrid`, `NuqatiToggleChip`, `NuqatiBottomBar`. Nothing in them has a fixed height; they follow the font size and the screen (`NuqatiScreen`).
- **Periodic maintenance.** A vehicle card first, then **one answer** in a coloured banner ("All services are up to date, next: Engine oil in 6,027 km" / "Overdue: Spark plugs" / "2 services are due soon"). The **service reminders** come next, **most urgent first**, each with a progress bar and the one number that matters ("8,027 km left", "Overdue by 4,000 km"). The two rare actions (new battery, new tyres) are two tiles side by side, after the reminders. Warranties are compact rows; the **history shows the newest three** with "Show all"; a record that still needs its invoice is outlined in amber with the button to add it right there. "ONLINE ONLY" is no longer a headline: it is a quiet line at the bottom.
- **Vehicle handover.** One short flow in steps: choose the vehicle (only while he holds none), photograph the vehicle (eight **photo tiles**: a camera and the name before, the **thumbnail** with a tick after, tap again to retake, a counter "5 / 8"), vehicle condition (a big odometer field, **Normal / Warning / Problem / Unknown** and **Normal / Damaged / Dirty** as segmented choices instead of drop-downs, dashboard warnings), missing items or damage (optional: equipment as tappable chips, each damage as a card with its own photo tile) and confirm. A **bar at the bottom** always says what is left ("Left: 3 photos · odometer · confirmation", a tap goes to it) and holds the one big button ("Receive vehicle" / "Return vehicle"); it hides while the keyboard is open. The old page put the message at the very bottom, out of sight; now it is in the bar and can be dismissed, and a failed send scrolls to the step that needs attention.
- **Words.** Everything the server sends as a code ("warning", "scratch", "spare_tire", "existing") is shown as a word in English, Arabic and Urdu (the old page showed the codes). Messages that had no Urdu now have it. The status ("pending_receipt") is a badge on the vehicle card ("Waiting for approval"), with a banner that says why the form is gone.
- **Smaller fixes on the way.** Removing one reported damage no longer throws away the photos of the others (they move with their damage); the damage dialog says what is missing instead of silently doing nothing; "Bad state:" no longer prefixes the server's messages.
- **Unchanged:** what is sent to the server and when; online-only handling (nothing saved on the phone, the camera file deleted at once); the constructors of both pages (`VehicleHandoverPage` gained an optional test camera); the invoice / warranty form screen.
- Tests: `driver_app/test/vehicle_handover_test.dart` (new: the rules of what is left to do, the words in three languages, the page against a fake server and a fake camera for receive, return, supervisor wait, offline, engine photo, missing equipment, damage and its photos, the shared building blocks, and the layout on 4 screen sizes x 2 font sizes x English, Arabic, Urdu) and `vehicle_maintenance_test.dart` (the reminders in plain words, the order of the page, the folded history); run by "Driver app analyze". `backend/test_driver_redesign_contract.py` pins what must not change (the server's routes and values, online-only, the building blocks above the icon painter, CI running the new test).
- Not proven here (no Flutter in this workspace): how it looks and feels on a real iPhone and Android phone; CI compiles and renders it.

### Changed: iPhone notifications with the app open, a trip-completed notice, and a notice when the recorder is ended

Asked for after testing the TestFlight build: with the app open a warning only appeared inside the app, not as a notification; the app must go on working when it is closed; and when a trip ends the driver must be asked to open Nuqati to see his score.

- **Notifications with the app open.** iOS shows a notification that arrives while its app is in front only when the app's notification-center delegate agrees. The iPhone app had none that answered for the recorder's own notifications, so a warning or a geofence alert was posted and then hidden by iOS, and the app showed a copy of its own that depended on the same missing delegate. `NuqatiNotificationPresenter` (in `NuqatiIOSNativeTracking.swift`) now asks iOS to show every notification as a banner with its sound and to keep it in the list, as it does with the screen locked. It remembers the delegate that was there (the notification plugin) and hands the taps on to it, and it puts itself back whenever a plugin takes the notification centre over (before every post and on every status call). The app's duplicate notification was removed, because it would show twice; the warning card inside the app stays. Every notification of the recorder now goes through one helper (`deliver`), which marks it as the recorder's own.
- **Trip completed.** The iPhone recorder now posts "Your trip has ended. Open Nuqati to review your driving score." (English, Arabic, Urdu: the words of the Android recorder) when it ends a trip, also with the screen locked or the app open. Not sent when the driver has turned alerts off, and not for a trip that ended more than 15 minutes ago (the app was closed for hours and has just been opened). The app uploads the trip when it opens, so the score is there when the driver follows the notice.
- **A notice when the recorder is ended.** iOS 26 does not start an app that the driver swiped away for a location event (reported on Apple's developer forums; Apple's documentation still says it does), so a recorder that is no longer running cannot be made to run again. While a trip is open the recorder now keeps a notification scheduled 3 minutes ahead (6 minutes while the vehicle is stopped, so a stop at a light is not nagged) and moves it forward every 30 seconds. While the recorder runs it never appears; if the app is ended it stops being moved and iOS itself delivers it: "Nuqati stopped recording your trip. Open Nuqati to keep it recording." Opening the app resumes the recording and removes the notice. It is removed when the trip ends, when tracking is stopped (sign-out, privacy mode) and when the driver has turned alerts off.
- **Starting again after the app is ended or the phone is restarted (as on Android, as far as iOS allows).** Android restarts its own service; on the iPhone only iOS can start an app, and only through its location services. The recorder now holds every one of them together and creates them again at every start, including a start in the background: significant-change updates and the 150 m exit circle (as before), a second 500 m circle (Apple's engineers say small circles can be reported late), the visit service (departures), and on iOS 17 and later a background activity session with the live-updates stream, plus on iOS 18 and later a service session for "Always" access. A start in the background is now recognised without the location key (Apple: the key is not always present). Apple's engineers state that these services start an app the driver removed from the app switcher, and start it after a restart of the phone once the phone has been unlocked; one developer report says iOS 26 stopped doing the first. `IOS_WAKE_STATE` now ends with `bg_session= service_session= live_update_age_s= live_update_error=`, and `last_wake=` names the service that started the app (`relaunch`, `relaunch_no_key`, `region_exit`, `wide_region_exit`, `visit`).
- **Diagnostics.** The `IOS_TRIP_LIVE` line in App Diagnostics ends its notification part with `presenter= stopped_notice= trip_notices=`: whether the presenter is in place, whether the "recorder ended" notice is scheduled, and how many "trip completed" notices were posted since the app started.
- Tests: `backend/test_ios_foreground_notifications_contract.py` (17, mutation-checked: no banner option, a notice left after sign-out, a post that bypasses the helper, a stale trip announced); updated `test_ios_trip_end_alerts_gps_contract.py`, `test_ios_background_start_geofence_contract.py`, `test_driver_geofence_alerts_contract.py`.
- Not proven here (no phone, no Swift compiler): `docs/IOS.md` section 5 items 24 to 27. Whether iOS starts a swiped-away app again is iOS's decision and differs by version; if it does not, the notice tells the driver within minutes. Nothing starts before the first unlock after a restart of the phone (Apple's rule).

### Changed: the Settings tab (profile, language, notifications) redesigned

Asked for after a screenshot of the Settings tab (iPhone and Android, one code base).

- **Explanations hidden.** "Driving safety notifications" and "Camera activity safety warning" were a title plus a long grey paragraph each. Each is now a row with an icon, the title, a small **"i"** and the switch. Pressing the "i" shows the explanation under the title (the "i" becomes a cross); it goes away again by itself after 8 seconds, or when the cross is pressed. Same words, English, Arabic and Urdu.
- **Vehicle buttons hidden until the list is pulled down.** "Vehicle handover & inspection" and "Periodic maintenance" no longer sit at the top of Settings. A small handle ("My vehicle", with a grabber and an arrow) shows; pulling the list down (or pressing the handle) shows the two buttons, swiping up closes them, and changing tab puts them back to hidden. Same panel and gesture as the iPhone home screen, now also on the Settings tab of both phones (the home screen's own panel stays iPhone only). The list can always be pulled, also when its content is shorter than the screen. The buttons are the same two as on the home screen ("My Vehicle · Receive / Return", "Periodic maintenance").
- **Language.** Three buttons in a row broke "English" into "Englis / h". It is now one rounded bar with three equal segments (English, العربية, اردو), the chosen one filled; each word is one line that shrinks to fit its segment, and the order is the same in every language. The sign-in screen had the same row and uses the same bar.
- **Driver profile.** The profile was four plain lines ("Name: …", "Company: 1 - حلول الريادة" mixing two directions). It is now a card: a round avatar with the first letter of the name, the name, a "Driver" tag, and one line each for the identity number (••••1234), the phone and the company with an icon, a small word and the value on the right. The number and the phone are always read left to right; a long company name wraps instead of overflowing.
- **Grouped cards and actions.** Language, the two switches and the actions sit in rounded cards with thin lines between rows; "Check tracking permissions" and "Change password" are rows with an icon and an arrow; "LOG OUT" is an outlined red button.
- Tests: `driver_app/test/settings_widgets_test.dart` (profile card, language bar, switch row, action rows and the pull-down panel on 8 screen sizes x 4 font sizes x English, Arabic and Urdu; run by `ci-flutter.yml`) and `backend/test_driver_settings_layout_contract.py` (10); updated `test_driver_service_records_contract.py`, `test_ios_trip_end_alerts_gps_contract.py`, `test_driver_ios_fixes_contract.py`.
- Not proven here (no Flutter in this workspace): how it looks and feels on a real iPhone and Android phone; CI renders the pieces.
### Fixed: the trip state after a trip, the end-of-trip countdown across a closed app, and geofence crossings on the iPhone

Reported from the real iPhone: after a trip ends the state should go back to "Waiting for trip"; a geofence entry/exit still gave no notification; and a countdown that was running restarted from the beginning when the app was closed and opened.

- **"Ended" for 10 seconds, then "Waiting for trip".** The state under the driver card stayed on "Ended" until the next trip. It now shows "Ended" for 10 seconds after a trip ends and then returns to "Waiting for trip" by itself. The points and events of the trip just finished stay below it.
- **The countdown survives closing the app (iPhone).** "Ends in N s" runs from two moments the recorder kept only in memory (when the vehicle stopped, and when it was last seen moving); a closed app lost them and the recorder gave the open trip a whole new 240 seconds. Both are now kept on disk (the moving moment at most every 5 seconds) and read back when the recorder starts, so the countdown goes on from the same moment. A trip found overdue when the app is opened ends at the moment it should have ended (4 minutes after the stop), not at the moment the app was opened. Android already kept its moment (`stationary_since_ms`).
- **Geofence crossings (iPhone).** A crossing was announced only while a trip was recorded, but a trip begins after about 10 seconds of steady movement, so leaving a yard or a gate was dropped. It is now announced when a trip is recorded or the vehicle moved at 10 km/h or more in the last 2 minutes. The inside/outside state is kept on disk (used if under 10 minutes old), so a crossing that happened while the app was closed is reported when the recorder restarts.
- **The phone now says why a crossing did not show.** The recorder counts crossings, keeps the last result (`announced`, `not_driving`, `alerts_off`), counts fixes skipped for accuracy (over 20 m) and the time of the last zone check. App Diagnostics gets `IOS_GEOFENCE_CROSSING n= name= inside= result= trip= notifications=` for every crossing and `IOS_GEOFENCE_STATE zones= inside= checked_age_s= skipped_accuracy= crossings= trip= policy=` once a minute. The cause of the missing notification could not be proven without the phone; these lines settle it on the next report.
- Tests: `backend/test_driver_trip_end_session_contract.py` (7) and `backend/test_driver_geofence_alerts_contract.py` (5); updated `test_ios_trip_end_alerts_gps_contract.py`, `test_ios_background_start_geofence_contract.py`, `test_driver_adaptive_layout_contract.py`.
- Not proven here (no phone, no Swift/Flutter): `docs/IOS.md` section 5 items 20 to 22.

### Changed: the Driving tab is one page that fits the phone, with a speed gauge

Asked for after two iPhone screenshots: the Driving tab was a list that had to be scrolled, with a mixed-direction line ("Company speed threshold · <company name>: 100 km/h") under the speed. It is now **one page without scrolling**, on iPhone and Android (one code base), sized from the phone's real width and height.

- **Speed gauge.** A ring that fills with the speed, green below the company's limit, amber from 90 % of it, red above it, with a white tick where the limit is. The big number sits inside the ring, and below it one short line, "Speed limit 100 km/h" (Arabic "حد السرعة", Urdu "رفتار کی حد"): the company name is no longer printed there, which is what mixed Arabic and English in one line.
- **Four counters** (speeding, harsh braking, harsh acceleration, harsh cornering) two by two, each with an icon, the word and the number; a counter above zero turns amber so the eye finds what happened.
- **One acceleration row** (acceleration / deceleration now, and "Severe events: N" as a pill that turns amber when there are some), then the connection status (two lines at most) and the GPS note as small lines at the bottom of the same page. The battery-saver notice still shows above the page when it applies.
- **Fits any phone.** The page fills the height between the top bar and the bottom tabs. The two small notes get exactly the room their text needs (measured with the system font size), the acceleration row a fixed share, and the gauge and the counters share the rest. Inside each box everything is scaled down, never cut, so no phone, font size or language overflows. Only when a phone is so small, or the font so large, that the gauge or the counters would fall below a readable minimum does the page scroll, instead of squeezing them further. A phone held sideways puts the gauge on the left and the counters on the right.
- Removed: the old Driving tab (`metricsTab`) and its `stat` tile helper.
- Tests: `driver_app/test/driving_board_test.dart` (165 cases: 11 screen sizes x 5 font sizes x English, Arabic, Urdu, plus the gauge, the very-small-phone scroll fallback and the sideways layout; run by `ci-flutter.yml`), and six new source contracts in `backend/test_driver_adaptive_layout_contract.py`. The logo painter test (`test_app_icon_contract.py`) reads everything after `NuqatiMarkPainter`, so the new classes sit above it.
- Not proven here (no Flutter in this workspace): how it looks and fits on a real iPhone and Android phone; CI renders it, a phone is the real check.

### Changed: the trip row of the driver home screen says "In trip" and "Waiting for trip"

- The one-word state next to the trip number was "Live" while a trip is recorded and "No trip" before one. It now reads **"In trip"** (Arabic "في رحلة", Urdu "سفر میں") and **"Waiting for trip"** (Arabic "بانتظار رحلة", Urdu "سفر کا انتظار"). "Ended" and "Privacy Mode ON" are unchanged. Both phones (the screen is shared). `backend/test_driver_adaptive_layout_contract.py` pins the words and their Urdu entries.

### Fixed: the iPhone does not start a trip when the app is closed, geofence crossings never showed, warnings were lost

Reported from the real iPhone after the previous fixes: only harsh cornering notifications arrived (not speeding, harsh braking, harsh acceleration), a geofence entry or exit never showed in the iPhone app, and the trip must start by itself with the app closed or the screen locked.

- **A closed app can start the trip.** The recorder was installed when the app's screen is created (`didInitializeImplicitFlutterEngine`). When iOS starts a closed app in the background for a location event there is no screen, so nothing installed the recorder or resumed the location updates. The app delegate now hands every launch to the recorder at once (`launched(byLocationEvent:)`), and the recorder asks iOS to start the app again with two services: significant-change updates and a 150 m fence around where the phone is parked (placed again at every stop; both need Always location access). A trip begun while the app was closed tells the driver ("Nuqati started recording your trip."), the diagnostics count how often iOS woke the app (`IOS_WOKEN_BY_LOCATION`) and show what decides it (`IOS_WAKE_STATE`: location permission, fence, errors). Privacy mode, sign-out and stop switch all of it off together. `ops/ios/prepare_ios_project.py` refuses an app delegate that lost the call.
- **Limits, stated plainly.** Whether iOS starts an app the driver swiped away depends on the iOS version (Apple's documentation says location monitoring does; developers report iOS 26 does not): the diagnostics show what the phone does. A trip begun while the app is closed is recorded on the phone and uploaded when the app next runs; its first few hundred metres are missing (iOS reports leaving the fence a little late).
- **Geofence crossings on the iPhone.** Only the Android recorder judged the company's zones. The iPhone recorder now does, with the same rules (circle or polygon, accurate fixes only, a crossing during a recorded trip, the first fix sets the starting state) and the same words in English, Arabic and Urdu: "Entered: …" / "Exited: …", and the advice "Entering …. Speed limit N km/h. Reduce your speed." when a zone with its own limit is entered too fast. A notification with the app in the background or locked, a banner while the app is open (same notification number, never twice).
- **No warning is lost with the app open.** The app showed only the last warning the recorder had made, so a braking warning followed a second later by a cornering warning (braking into a turn) was never shown. The recorder now lists its last warnings and the app shows each one once.
- **Why only cornering arrived, and how to see it.** Cornering is judged from the change of heading (3.5 m/s² sideways from 20 km/h: an ordinary turn at 40 km/h), braking and acceleration from 3 m/s² (about 11 km/h in one second) and speeding from the company limit (100 km/h by default), so a normal drive reaches the first and not the others. Nothing in the code made the other three impossible, and the code is unchanged. What was missing was a way to tell: the `IOS_TRIP_LIVE` line now carries the limits in force and the peak speed, braking and acceleration of the drive (`limit_kmh peak_kmh brake_limit peak_brake accel_limit peak_accel policy zones`), and `docs/IOS.md` item 18 says how to lower the company's values for a test.
- Tests: `backend/test_ios_background_start_geofence_contract.py` (17); updated `test_ios_trip_end_alerts_gps_contract.py` and `test_ios_upload_ids_contract.py`.
- Not proven here (no phone, no Swift/Flutter): `docs/IOS.md` section 5 items 18 to 20.

### Fixed: the iPhone trip that never ended indoors, driving warnings, the GPS sign; two buttons removed

- **A trip now ends by the clock.** The recorder ended a trip only for a fix that passed the filters (accuracy 30 m or better, speed known); inside a building every fix was thrown away before the "stopped for 240 s" rule, so nothing ran it again: the app's countdown reached "Ends in 0 s" and the trip stayed open. A 5-second timer in the recorder (`checkTripEnd`) now closes the trip 240 s after the last moment a fix showed movement (or 240 s after the first stopped fix), whether or not any fix arrives, and the countdown in the app follows the same clock (`idleSince`). A tunnel or basement of more than four minutes without a usable fix also closes the trip; driving on starts a new one.
- **Driving warnings with the app open.** The recorder posts a local notification for speeding, harsh braking, harsh acceleration and cornering, but iOS does not show a notification posted while the app is open. The app now shows a fresh warning (under 20 s old) itself, with the same notification number as the recorder's (never twice), as a banner and in the card. All seven kinds are worded in English, Arabic and Urdu (the "excessive" ones were raw text), and the recorder keeps why a notification failed. *Enable alerts* at the start of a trip now asks iOS for permission first (a phone that was never asked had nothing to switch on in Settings) and opens Settings only after a "no". The numbers-only line `IOS_TRIP_LIVE` in App Diagnostics now ends with `notifications=allowed|denied|not_asked` and `last_alert_error=`.
- **The GPS sign follows the recorder on the iPhone.** It was fed by the app's own position stream, which does not run there, and a watchdog on that stream turned it orange again: it could never be green. Green = the recorder has an accepted fix (accuracy 30 m or better, known speed, not older than 12 s) updated in the last 15 s; a tap on the sign says what is missing. The recorder now tells apart `weak_signal` (indoors), `stale_fix`, `no_speed`, `speed_spike`.
- **Removed from Settings (both phones):** *Send test notification* and *Refresh GPS acquisition*, with their code. A push is checked by sending a message from the dashboard; the server's test route stays.
- Tests: `backend/test_ios_trip_end_alerts_gps_contract.py` (13), updated `test_driver_push_contract.py` and `test_ios_upload_ids_contract.py`, a Dart test for the tappable sign.
- Not proven here (no phone, no Swift/Flutter): `docs/IOS.md` section 5 items 16 (trip ends indoors), 17 (GPS sign) and 18 (warnings). Unchanged: iOS never runs an app the driver force-quit, so no warning and no recording then.

### Changed: the driver home screen follows the phone (iPhone and Android) and says less

- **Layout from width and height.** `NuqatiScreen` (`driver_app/nuqati_adaptive.dart`) turns the real size of the screen into "tight" (height under 700 or width under 350 dp: a small iPhone or Android phone, a phone held sideways, a split screen), normal, or roomy (a tablet). Panel and page padding, the bottom bar (56 dp tight, 64 normal), the tile heights and the big speed number follow it; the score ring also stays within about a fifth of the screen height (never below 112 dp). The live counters are narrower tiles in even rows (three and two, not four and one).
- **Less text.** The driver card is one compact card: name, then icons with short texts (company, plate, model, door, odometer) instead of "Company:", "Vehicle:", "Model:", "Door number:", "Odometer: ... (live estimate)"; a running trip puts "≈" in front of the odometer. The trip row reads "Trip #5 · Live" (was "Trip #5 · Trip in progress"), "Ends in 12 s"; the "MY SAFE TRIP" heading, the "pull down to show" line under the iPhone handle (still read by screen readers) and the "By Al-Riadah Workshop" line in the app bar (still on the sign-in screen) are gone; the points rule and the footer are shorter, in English, Arabic and Urdu.
- Tests: `adaptive_layout_test.dart` now also renders the driver card in three languages on nine screens (including a small iPhone and a phone held sideways) at six font sizes, and checks the screen classes and the ring's height limit; `test_driver_adaptive_layout_contract.py` pins the wiring and the shorter texts.
- Not proven here: how it looks and whether the trip screen fits without scrolling on a real phone (`docs/IOS.md` section 5 item 15).

### Fixed: the iPhone stopped uploading with the screen locked

- **Cause.** The app keeps its sign-in token, the driver and vehicle it records for, the driving policy and its switches in the iPhone keychain, and the plugin's default there is "readable only while the phone is unlocked". The recorder keeps the app running in the background, so the upload service and the heartbeat did run with the screen locked, but every keychain read failed: no token and no recording owner, so nothing was sent (the dashboard showed the driver as stale) until the phone was unlocked. With the phone unlocked and the app in the background everything worked, so the first test looked fine.
- **Fix.** All of the driver app's storage now uses "after first unlock" (`nuqatiSecureStorage`; no effect on Android). Entries saved by earlier builds are moved once at the first start (`nuqatiMoveKeychainToFirstUnlock`: take out, save again, read back, put back the old way on failure, so the worst case is signing in again). The iOS simulator job checks the move on a real keychain (`integration_test/ios_smoke_test.dart`).
- **Not provable here.** That a locked phone can now read the entries needs a real drive with the phone locked: `docs/IOS.md` section 5 item 14. Still true and unchanged: iOS never relaunches an app the driver force-quit, and nothing runs after a restart until the phone has been unlocked once.
- `backend/test_ios_locked_screen_contract.py` (5 tests).

### Fixed: the iPhone never uploaded anything (queued points and trips, no distance, no violations)

- **Cause.** The iPhone numbered its GPS points and events "ios_1", "ios_2" ... and the server wants an id of at least 8 characters, so the first 999 were refused with 422. The phone treated that as "try again" and sent the first point for ever, so nothing was uploaded, no trip could finish, and the dashboard showed queued points and trips (4217 and 4 on the first test phone) with no distance, odometer change or violations. Android's "native_1" is long enough, so it never showed there.
- **Server:** a point or event id may now be 4 characters or more (`app/features/trips.py`), so the iPhone build that is already installed starts uploading as soon as this is deployed, without a new TestFlight build.
- **App:** iPhone ids are padded (`ios_0001`; from 1000 on they are what they always were, so nothing already on the server changes); points and events already waiting on the phone are renamed once at start; a 422 from the request check itself (a point that can never be accepted) is set aside in `gps_sample_sync_errors` instead of stopping every point behind it.
- **Recorder (Swift):** distance and violations were judged only when two fixes were at least 1.0 s apart. GPS times are not exactly one second apart, and a rule like that can discard nearly every pair of fixes. The test phone had 4217 recorded points and no violation at all, which fits. Distance now counts for any step up to 15 s (the displacement checks stay), violations are judged from 0.5 s (cornering from 0.7 s). This part is a reasoned fix that cannot be proven without driving: the new diagnostics line `IOS_TRIP_LIVE distance_m=.. step_s=.. speed_kmh=.. gps=.. fresh=..` (once a minute during a trip, numbers only) shows in Maintenance > App Diagnostics what the phone saw.
- `backend/test_ios_upload_ids_contract.py` (9 tests; reads the server's real limits).

### Android: a notification when a manager sends a message, also with the app closed

#### Added
- **Push notifications through Google (Firebase Cloud Messaging) for the driver app on Android**, the same behaviour as on iPhone: when a manager sends a message the server sends one short notice ("You have a new message", in the driver's language, never the message itself) to the driver's Android phones. The server signs in with a Firebase service-account key, uses the FCM HTTP v1 API and forgets a phone only when Google answers `UNREGISTERED`.
- **Server:** migration `0012` (`push_devices` accepts `android` next to `ios`; the token column holds 512 characters); `platform` in the register, unregister and test calls (a build that sends none is read as iPhone, so installed iPhone apps keep working). Settings `NUQATI_FCM_SERVICE_ACCOUNT` and optional `NUQATI_FCM_PROJECT_ID`; inert when unset.
- **App (Android):** the Firebase token is read through the existing native channel and registered like the iPhone address (case kept: Android tokens are case-sensitive). The *Send test notification* button now exists on both phones. The generic notice is removed as soon as the app shows the real messages, so a message is not announced twice.
- **Build:** `ops/android/prepare_firebase.py` adds the Firebase library and the resources from the secret `DRIVER_GOOGLE_SERVICES_JSON` (no Google Gradle plugin). The signed release fails on a file that does not match the package; the test APK only warns. Pull requests now build the debug APK too (nothing is published for them), so an Android mistake fails before the merge.
- Setup (Firebase project, service-account key, secrets) and troubleshooting: `docs/OPERATIONS.md` section 16. New rows in `docs/compliance/SECRET_ROTATION.md`, `DATA_INVENTORY.md`, `DATA_SUBJECT_REQUESTS.md`.

#### Tests
- `test_fcm_logic.py`, `test_prepare_firebase.py`, `test_push_contract.py` and `test_driver_push_contract.py` (updated), `test_push_postgres.py` (Android registering, test button, delivery beside the iPhone, a phone Google forgot, Google unreachable), Dart tests for the Android wording.
- Not provable here: that Google accepts the key and shows the notification. The in-app test button is the check on a real phone (`docs/OPERATIONS.md` section 16).

### Android: the release workflows upload to Google Play by themselves

- **Build Nuqati Driver signed AAB (Google Play)** and **Build Nuqati Manager signed AAB (Google Play)** now have a *play_track* choice (`internal` by default, `alpha`, `beta`, `production`, `skip`). After the signed bundle is saved to the draft GitHub release, `ops/android/play_upload.py` uploads it to that track through Google's Publishing API (open an edit, upload, assign to the track, commit). `production` is uploaded as a draft that a person rolls out in Play Console; a brand-new app that Google still treats as a draft gets a draft release automatically.
- Inert until the GitHub secret `PLAY_SERVICE_ACCOUNT_JSON` exists: without it the step says so and the run succeeds, so releases work as before. The key is never printed. A refusal by Google prints its answer and what to fix, and the bundle is already safe in the draft release.
- Standard library only (the RS256 sign-in signature is made by the `openssl` program of the runner), no third-party action holding the store key. `backend/test_play_upload.py` (21 tests) runs the whole exchange against a fake Google and checks the signature; `backend/test_play_upload_contract.py` pins the workflow wiring.
- Setup steps, the track table and the error table: `docs/OPERATIONS.md` section 15. New row in `docs/compliance/SECRET_ROTATION.md`.

### Fixed: the TestFlight run stopped at signing once the app asked for push ("Your team has no devices")

- The Push Notifications entitlement makes Xcode create a development provisioning profile when it archives, and Apple will not create one for an Apple Developer account without a registered device. The *Archive and sign* step now says so in the log (a one-sentence error that names the step) instead of leaving only Xcode's text, and `docs/IOS.md` section 2 has a new step 4b: register your own iPhone once (Devices > + > its UDID, how to read it on Windows and on a Mac). No code change to the app or the server is needed. The archive log is kept only on the runner, as before nothing leaves it.

### iPhone: a notification when a manager sends a message, also with the app closed

#### Added
- **Push notifications through Apple (APNs) for the driver app on iPhone.** Until now the iPhone found a message only while the app was open or running in the background. When a manager sends a message, the server now asks Apple to show a notification "You have a new message from your company" (English, Arabic or Urdu, as set in the app) on the iPhones of the drivers addressed. The notification never carries the title or text of the message, because it passes through Apple and is shown on a locked screen; the driver opens the app to read it. Nothing is sent, and nothing else changes, until the server has an Apple push key: `docs/OPERATIONS.md` section 14 lists the three settings (`NUQATI_APNS_KEY`, `NUQATI_APNS_KEY_ID`, `NUQATI_APNS_TEAM_ID`). Sending a message can never fail or wait because of push (it runs in a background thread and swallows every error).
- **Server:** migration `0011` (`push_devices`: one row per phone, unique address, deleted with the driver, at sign-out, when Apple says the app is gone, or after 180 days without registering); `POST /api/v1/mobile/push/register`, `/unregister` and `/test` (driver login required; the test is limited to 5 presses, then one a minute); `app/push_logic.py` (the key read in any form a pasted key arrives in, the ES256 token kept 40 minutes, Apple's answers) and `app/features/push.py`; `httpx[http2]` added to the hash-locked requirements (Apple's push service is HTTP/2 only).
- **App (iPhone):** the app asks Apple for the phone's address at every start (also when notifications are not allowed; showing them stays the driver's choice), gives it to the server at every sign-in and inbox check (once, then again only when it changes or after 12 hours), and takes it back at sign-out. *Settings > Send test notification* sends one and says in words what happened (not allowed in iOS, not registered, server not set up, Apple refused and why, sent). The generated Xcode project gets the Push Notifications entitlement (`Runner.entitlements`); the privacy answers now name the Device ID.

#### Tests
- `backend/test_push_logic.py` (46 tests, real P-256 keys and a fake Apple), `test_push_contract.py`, `test_push_postgres.py` (CI database: registering, moving a phone to another driver, the ten-phone limit, sign-out, every state of the test button, a message reaching exactly the phones of the drivers addressed in their language without its text, never failing the send), `test_driver_push_contract.py` (mutation-checked), entitlement cases in `test_ios_prepare_project.py`, and `driver_app/test/driver_push_test.dart` (CI "Driver app analyze").
- Not provable here: that Apple accepts the key and shows the notification. `docs/IOS.md` section 5 item 13 is the check on a real phone, and the in-app test button is the diagnostic.

### Driver app (iPhone): shortcuts behind a pull-down, Low Power Mode, every screen size, workshop location by itself

#### Changed
- **iPhone home screen: Messages, My Vehicle (receive / return), Periodic maintenance and My awards are hidden until the driver pulls the list down.** What stays visible is a slim handle with the number of unread messages, so a new message is never hidden completely. Swipe up (or tap the handle) to hide them; choosing one hides them again on return. Only a finger drag counts (a quick scroll back to the top does not open it). Android is unchanged.
- **Low Power Mode (iPhone).** iOS cannot switch it off for an app, so the app now (1) shows an orange banner on every screen while it is on, with *Open Settings* and *I turned it off*, (2) asks with a prompt that cannot be closed by touching outside it, when the driver is not on a trip and again every ten minutes while it stays on, with the way to turn it off (Settings > Battery > Low Power Mode, or Control Centre) and the Shortcuts automation tip, in English, Arabic and Urdu, and (3) the native recorder posts a notification the moment it is turned on while the app is closed. The old prompt said "Android settings" and its button did nothing on iPhone. Android keeps its own one-time Battery Saver prompt.
- **Every iPhone screen.** The page keeps clear of the notch / Dynamic Island and the home indicator (safe area), and on a wide screen (a phone held sideways) it is one 600 wide column in the middle instead of stretching across. The driver iOS project is **iPhone only** (no iPad layout nobody designed, no iPad screenshots for the App Store; it still installs on an iPad in a phone-sized window). Both apply to Android as well where the screen is wider than 600 or has a cut-out.
- **Workshop request: the location is found by itself, on Android and iPhone.** The question "Share current location?" is gone. A fresh position (up to 10 seconds) is sent with every request; if the phone cannot give one, its last known position is used when it is under 10 minutes old; otherwise the request goes without one (it is never held back). The dialog says "Your location is sent with the request so the workshop can find you." and the confirmation says whether it was sent. One position only: tracking and Privacy Mode are not touched, and no permission dialog is opened from here.

#### Tests
- `driver_app/test/driver_help_test.dart` (CI "Driver app analyze"): the pull-down on a bouncing (iPhone) and a clamping list (opens on a pull, closes on a swipe up, ignores a short pull and a fling, off when disabled, tap on the handle, unread badge), the Low Power Mode words and prompt, the position rules (fresh, recent, too old, no time, future, errors), and the shortcuts and banner on 13 iPhone screens (SE and Display Zoom to Pro Max, portrait and sideways) x 4 font sizes x English, Arabic and Urdu.
- `backend/test_driver_ios_fixes_contract.py` (14 source tests, mutation-checked) and two in `backend/test_ios_prepare_project.py` (iPhone only for the driver, not the manager; a template without the setting is refused).

### Fixed: the first TestFlight run stopped at signing (the API key)

#### Fixed
- **The iOS release no longer depends on how the `.p8` key was pasted.** The first run of *Release Nuqati iOS to TestFlight* built the app, then stopped at *Archive and sign* with `Invalid authentication key credential specified (CryptoKitASN1Error.invalidPEMDocument)`: Xcode could not read the key because it arrived in GitHub changed (Windows line endings, lines run together, a BEGIN/END line missing, quotes, or the whole file base64-encoded). A new script, `ops/ios/store_api_key.py`, rebuilds the file exactly as Apple issues it and checks that it is a real elliptic-curve private key **before** Xcode starts; a key that cannot be used stops the run at once with a sentence that says what to do (for example, "an ID was pasted instead of the file", "the key is cut short"). It never prints the key. Spaces or line breaks stuck to the Team ID, Key ID and Issuer ID are removed too.

#### Tests
- `backend/test_ios_api_key.py` (32 tests): real P-256 keys damaged 15 ways (all repaired to the byte-identical file, and loaded by a real key reader), 12 secrets that must be refused (the Key ID, the Issuer ID, a file name, a cut key, an RSA key, a traditional-form key, nothing), the log never holds any part of the secret, the file is owner-only, and the workflow uses the script after the checkout.

### Phase 10.1: the logo is built into the apps

#### Changed
- **The app icon has no box or edge any more.** The Android launcher icon used to be made from a 110 x 95 pixel picture with transparent rounded corners, so it looked like a small photo with an edge and blurred on large screens. It is now an **adaptive icon**: the navy of the app fills the whole icon and the Nuqati mark sits on it, so every phone shape (circle, rounded square, squircle) is filled edge to edge. Old Androids use the full-size square. Both apps (driver and manager).
- **The logo inside the apps is drawn by code, not loaded as a picture.** The sign-in screens of the driver app and the manager app showed the small picture in a tinted tile; they now paint the mark itself (`NuqatiMark`), which has no tile, no edge and stays sharp at any size.
- The browser tab shows the Nuqati mark (`web/public/favicon.svg`, a vector). The dashboard had no tab icon before.

#### Removed
- `assets/nuqati_icon.png` (the 110 x 95 picture) from both apps. Nothing used it any more.

#### Tests
- `backend/test_app_icon_contract.py` (9 tests): the icon files, the adaptive-icon settings in both apps and every workflow, the mark staying inside the circle every Android phone shows, the same mark as the iOS icon, the Dart painter using the generator's measurements. Each check fails when its target is broken.
- `driver_app/test/nuqati_mark_test.dart`: paints the widget and compares it with the iOS icon, checks the ring holes stay open and the size is kept. The Android build workflows now fail if the adaptive icon was not generated.

#### Not done / to know
- Needs a new driver release and a new manager build to reach phones. Nobody has looked at the icon on a real phone yet.
- Phones on Android 11 and older still show a plain screen for a moment while the app starts, before the app draws its own screen (Android 12 and newer show the new icon there). A start screen with the logo for those phones is not built.
- The winged "Solutions" logo on the dashboard's sign-in and side menu is a picture with a dark background. It cannot be blended into the page without the original artwork (a vector or a picture with a transparent background); send it and I will swap it in.

### Phase 6.5b: "My awards" in the driver app

#### Added
- **A "My awards" button under "Messages" on the driver's home screen** (English, Arabic, Urdu). It opens one page with three parts:
  - **My awards**: a card for every award the driver won, newest first. Gold, silver and bronze for the three best drivers of a month, teal for *Most Improved*, a plain card for a
    place from 4 to 10 on the honour roll. Each card shows the award, the month, the score (with "lower is better" where the company uses Flexible RAG), the company and,
    where there is a certificate, its number (the number a fleet manager prints on the paper certificate and anyone can check with the QR code). A revoked award is not shown.
    No awards yet says what will appear here and nothing else: no rank, no comparison.
  - **Honour roll**: the top drivers of the company for the latest published month, and a month chooser for the earlier ones. A driver who hid their name appears as
    "A driver (name hidden)"; the driver's own line is marked **You** and always shows their own name. Drivers never see a full ranking, only the honour roll, as before.
  - **Hide my name from other drivers**: a switch, saved at once on the server; if the server refuses, the switch goes back and says why. The fleet manager still sees the name.
- The page is online only and keeps nothing on the phone (no cache, no log); it asks for `GET /api/v1/mobile/recognition`, `GET /api/v1/mobile/recognition/{month}` and
  `PUT /api/v1/mobile/recognition/preferences`, all of which already existed.
- `driver_app/nuqati_network.dart` gained `nuqatiHttpPut` (a PUT sets a value, so it may use the backup host like a GET; an arbitrary POST still may not).
- Tests: `driver_app/test/driver_awards_test.dart` (CI "Driver app analyze": words and month names in three languages, awards and honour roll as the server sends them, a hidden
  name stays hidden, certificate numbers only where there is a certificate, the switch saved / refused / undone, month choice, no internet, and the layout at five widths x four font
  sizes x three languages) and `backend/test_driver_awards_contract.py` (source: the routes and methods, the exact fields read, nothing written but `hide_name`, nothing stored on the
  phone, the score model and the names equal the server's and the dashboard's, the button, every build copies and analyzes the file).
- The new Dart file is copied and analyzed by every build that already did so for the inbox (Android debug and release builds, iOS project, "Driver app analyze").

#### Needs a release
- This reaches phones only with the next **driver app release**, together with the message inbox (#46) and the earlier driver changes. Nothing on the server changed.

#### Not included
- A shareable card (an image for WhatsApp): it needs a sharing package and a decision on what leaves the phone. The certificate number and the public check page (Phase 6.6) are the way
  to prove an award today.
- A notification when a month is published (it needs a real push service, see Phase 6.5a); the fleet manager can still send the "best driver" announcement to the inbox.

### Phase 6.6: certificate QR code, issue date and public check page

#### Added
- **The printed certificate now carries the date it was issued and a QR code.** The date is the day the month's recognition was published, written out in English and Arabic
  ("Issued on 2 December 2026" / "تاريخ الإصدار 2 ديسمبر 2026"), Saudi time, Gregorian, Western digits. The QR code sits at the foot of the page (25 mm square, with its quiet
  border) with a bilingual line "Scan to check this certificate". It is drawn on the page itself, so it prints crisply and nothing is fetched to make it.
- **A public check page.** Scanning the code (or typing the address) opens `/?certificate=NQ-XXXX-XXXX-XXXX` on the dashboard **without signing in**. It says only whether the number is
  **valid** or **revoked**, which award it was (Best Driver, Second or Third Place Driver, Most Improved Driver) and the month, in English and Arabic. It never shows the driver, the
  company, the score or the reason for a revocation: whoever holds the paper compares the award and the month with it. An unknown or malformed number gets the same "not found"
  answer, and a page that cannot be reached never says "valid". The page asks search engines not to index it.
- **API.** `GET /api/v1/public/certificates/{number}` returns `{status, kind, rank, month}` and nothing else. The number is accepted however it was typed (lower case, spaces, no
  dashes). It is throttled per address and per number (HTTP 429 with `Retry-After`) and is never cached (`Cache-Control: no-store`), so a revoked certificate shows as revoked at once.
- `web/src/qrEncoder.ts`: a small QR encoder (byte mode, error-correction level M, versions 1 to 15, about 330 bytes) with no dependency and no import. A longer text is refused, not drawn
  wrongly.

#### Checked
- `web/tests/qr_encoder.test.ts`: the Reed-Solomon bytes against the worked examples of the standard, capacities, finder / timing / format information, and three golden matrices that were
  each decoded back to their text with an independent decoder (OpenCV) when they were made. `web/tests/certificate_check.test.ts`: the Saudi issue date, the number in any typing,
  the address the QR code opens, the words of the check page.
- `backend/test_certificate_check_postgres.py` (CI, real PostgreSQL): valid for each kind, exactly four fields and never a name, company, score or reason, revoked at once, loose typing,
  unknown and malformed numbers all the same 404 without caching, no sign-in needed, throttle. `backend/test_certificate_check_contract.py` (source): the route the page calls is the
  route that exists, the alphabet is the same on both sides, the route is on the reviewed public and throttled lists, nothing private is read, nothing leaves the page when the code is drawn.
- `web/scripts/check-certificate.mjs` (real Chrome): the date and the QR code on every printed certificate, the printed PDF is still exactly one A4 landscape page, the public page on a
  desktop and on a phone in every state (valid, revoked, not found, busy, error, malformed number). A control with an oversized QR code must fail. The QR code of the printed page was
  also read back with an independent decoder to the exact address.

#### Notes
- The code holds the dashboard's own address (`window.location.origin` of the page where the manager prints), so print from the address your drivers' paper should point to.
- A certificate printed before this change has no code; opening it again shows the new layout.

### Phase 10.3: a photo of the driver and of the vehicle (dashboard)

#### Added
- **A photo block on the driver page and on the vehicle page (add and edit).** A manager chooses a picture (JPEG or PNG, from the computer or the phone's camera or gallery) and sees it at once. *Change the photo* replaces it; *Remove the photo* asks first.
  When editing, the photo is saved the moment it is chosen (it does not wait for Save). When adding, it is kept in the page and sent right after the driver or vehicle is created; if it cannot be sent the driver or vehicle is still added, and the message says the photo was **not** saved so it can be added from the record (adding the record again would make a second one).
- **The browser makes the picture small before it is sent**: a driver's photo is cropped to the centred square and made at most 512 pixels a side, a vehicle's keeps its whole picture and is made at most 1280 pixels on the longest side (both are never enlarged and get smaller again if the file is still too big), and it is re-drawn as a new JPEG, which also drops the hidden data a phone puts in a photo (where it was taken, the camera). A file that is not a JPEG or PNG, is bigger than 30 MB or is smaller than 32 pixels is refused in words (English and Arabic).
- **Who can do what.** Driver photo: super administrator, company administrator and fleet manager (set, see, remove). Vehicle photo: set and remove by super administrator and company administrator; seen also by fleet manager, representative and workshop staff. The driver and manager phone apps do not show or send photos in this phase. Another company's driver or vehicle, and one that does not exist, get the same "not found" answer.
- **API** (all need sign-in; the token goes in a header, never in the address): `GET|PUT|DELETE /api/v1/drivers/{id}/photo`, `GET /api/v1/drivers/{id}/photo/info` and the same four for `/vehicles/{id}`. The picture is answered with `Cache-Control: private, no-store`. Replacing or removing is limited to 20 requests, then 0.1 a second (6 a minute), together with the other report calls.
- **The server checks the picture again**: it must really be a JPEG or PNG (first and last bytes and a readable size), 32 to 4096 pixels a side, at most 600,000 bytes (the browser aims for 450,000); a too long request is stopped before it is decoded.
- **Database**: migration `0009` adds `driver_photos` and `vehicle_photos` (one row per driver or vehicle; the picture is stored in the database like the handover photos and the service invoices). A photo goes when its driver or vehicle is deleted. No existing table is changed.
- **Audit**: `driver.photo_set`, `driver.photo_remove`, `vehicle.photo_set`, `vehicle.photo_remove`, with only the size, the pixels and whether it replaced one. The picture is never in the audit log, the logs or any other answer.

#### Good to know
- A driver's photo is personal data. It stays when a driver is anonymised (the driver's row stays), so the erasure steps in `docs/compliance/DATA_SUBJECT_REQUESTS.md` now name `driver_photos`. There is no retention period for photos yet (a later change, with the other retention rules).
- Pictures are not shown in the drivers and vehicles lists in this phase (thumbnails are a possible follow-up).
- Photos are not in the repository: the tests make their own small synthetic pictures.

#### Tests
- `backend/test_photos_logic.py`, `test_photos_contract.py`, `test_photos_postgres.py` (see `docs/DEVELOPMENT.md`); `web/tests/photo_ui.test.ts` (the rules and words in English and Arabic); `web/scripts/check-photo-field.mjs` (workflow "Web UI in a real browser": the block alone and on both real pages in headless Chrome, a big phone picture made smaller, refusals, Remove asking first, nothing for a viewer who may not edit, Arabic, a phone-sized window; two broken runs must fail), and a new scene in the driver page check that the add page hands the chosen picture up with the driver.

### Phase 8.7: one page to add and to edit a driver

#### Changed
- **"+ Add driver" opens the same page as editing a driver.** Before, adding was a small form inside the drivers list and editing was a second page with its own boxes and its own rules. Now there is **one**
  page (`DriverEditPage`) and one set of rules (`web/src/driverFormUi.ts`).
  - *Adding*: the page says "Add a driver", the company is shown and cannot be changed, every box starts **empty** (the old form came with a test name already typed in), and **Create driver & enable login**
    stays closed until something is entered. The mobile number must be international (`+9665…`, the same rule the server applies), the ID 4 to 40 characters, the site (company accounts only) 2 or more,
    and the private temporary password 12 to 128 characters, each refused in words before anything is sent. Only free vehicles of the company can be chosen (the old list could offer a vehicle the server then refused).
    There is no status box, last-login box or phone sign-in section on a new driver, because nothing exists yet.
  - *Editing*: as before, plus the same refusals in words; only what changed is sent; the phone sign-in and password section is unchanged.
  - *Both*: the server's refusal (for example "Phone number already registered in this company") is shown on the page and what was typed stays; **Cancel** asks before typing is thrown away
    ("Discard this new driver?" / "Discard unsaved driver changes?") and closes at once when nothing was typed; English and Arabic (right-to-left). The "+ Add driver" button is shown to the three roles the server
    lets onboard a driver (super administrator, company administrator, fleet manager).
- The site rule now lives in one place. `siteToSend` and `siteIsValid` were removed from `accountTypeUi.ts`; the driver page gets `needsSite` from the account type (`siteRequired`) and `driverFormUi.ts` does the rest.
- Nothing changes in the API or the database: the page sends exactly the fields `POST /api/v1/drivers/onboard` and `PATCH /api/v1/drivers/{id}` already accept.

#### Fixed
- **An individual's driver can now have the ID changed.** The old editor insisted on a site as well, and an individual's driver has none, so the change was always refused. The editor now hides the site box for an
  individual (as the add form already did) and never sends one.

#### Tests
- `web/tests/driver_form.test.ts` (11 tests, plain Node): the phone rule and its normalisation, what counts as a change, every refusal in English and Arabic, what is sent when adding and when editing, the free-vehicle list, the wording.
- `backend/test_driver_one_form_contract.py` (source): what adding sends equals the server's `DriverOnboarding`, what editing sends equals `DriverEdit` (no company transfer), every limit equals the server's, the phone rule is the
  server's, the old inline form and its states are gone, the password is only typed into a password box and kept nowhere, and the browser workflow runs the check below. `test_account_type_contract.py` follows the site rule into the new module.
- `web/scripts/check-driver-form.mjs` (workflow "Web UI in a real browser"): the real page in headless Chrome on a desktop and a phone; two deliberately broken runs (a box far too wide, the free-vehicle rule ignored) must fail their own checks.

### Secret scan: one false alarm silenced

#### Fixed
- The advisory **Secret scan (gitleaks)** reported `_TEMPORARY_PASSWORD_ALPHABET` in `backend/app/features/auth_accounts.py` as an API key. It is the set of letters and digits a temporary password is
  drawn from, not a credential. `.gitleaks.toml` now allows it, only when both that name and that file match, so the same text anywhere else is still reported. A change to `.gitleaks.toml` now runs the scan on its pull request.

### Phase 8.6: one page to add and to edit a vehicle

#### Changed
- **"Add a new vehicle" opens the same page as editing a vehicle.** Before, adding was a small form inside the vehicles list (six boxes, its own rules) and editing was a second page with its own boxes
  and its own rules: a field added to one was easily forgotten in the other. Now there is **one** page (`VehicleEditPage`) and one set of rules (`web/src/vehicleFormUi.ts`).
  - *Adding*: the page says "Add a vehicle", the company is shown and cannot be changed, every box starts empty (class Light), there is no "Registered" badge or Vehicle ID yet, the odometer box is the first
    reading (optional, not a correction), and **Add vehicle** stays closed until a plate number is entered. Only drivers of this company who are not yet on another vehicle can be chosen.
  - *Editing*: unchanged for the manager. Only what changed is sent; the odometer correction (with its reason of 5 or more characters) is still for a super administrator only.
  - *Both*: the model year is checked against 1900 to 2100 in the box and again in words before anything is sent; a refusal from the server (for example a plate that already exists) is shown on the page and
    what was typed stays; **Cancel** asks before typing is thrown away ("Discard this new vehicle?" / "Discard unsaved vehicle changes?") and closes at once when nothing was typed; English and Arabic (right-to-left).
- Nothing changes in the API or the database: the page sends exactly the fields `POST /api/v1/vehicles` and `PATCH /api/v1/vehicles/{id}` already accept.

#### Tests
- `web/tests/vehicle_form.test.ts` (14 tests, plain Node): the rules the page uses (year and odometer limits, which fields count as changed, what is sent when adding and when editing, the free-driver list, the wording).
- `backend/test_vehicle_one_form_contract.py` (source): what adding sends equals the server's `VehicleCreate`, what editing sends equals `VehicleEdit`, the old inline add form and its six states are gone from `App.tsx`,
  only the two allowed roles see the Add button, and the browser workflow runs the check below. `test_vehicle_class_contract.py` follows the class box into the shared form.
- `web/scripts/check-vehicle-form.mjs` (workflow "Web UI in a real browser"): the real page in headless Chrome on a desktop and a phone, about 70 checks each; two deliberately broken runs (a box far too wide, the free-driver rule ignored) must fail their own checks.

### Phase 10.4: subscriptions (a switch, a free trial, a price per vehicle, invoices)

#### Added
- **A subscription system that is OFF until a super administrator switches it on** (Subscription page, *Subscriptions are switched on*). Nothing changes for any company before that: no trial clock is shown, no invoice exists, no change is ever refused.
- **The usual shape of a subscription.** A free trial (number of days set by the super administrator, 30 by default), then **a price per vehicle per month**, paid for 1, 3 or 12 months at a time (*Monthly*, *Every 3 months*, *Yearly*); the longer periods can carry a discount (5% and 15% by default, 0 to 90 allowed); a tax percentage (15% by default, 0 to 50) is added; a **grace period** (7 days by default, 0 to 90) after a paid period ends before changes are paused; the invoice is issued a number of days **before** a period starts (7 by default, 0 to 60). All of these are settings on one page, with an example in amounts under them (a company with 10 vehicles), and only the settings that were changed are sent.
- **Per company:** the super administrator can give a company **its own price**, mark it **free of charge** (no invoices, never paused), **add days to its trial**, write a private note, or **start billing again from today** for a company that was paused and is coming back.
- **Invoices.** Each company sees its invoices (company administrator and fleet manager; a representative sees only the open one named on the page), with the period, the number of vehicles counted that day, the price, the discount, the tax, the total and where it stands (waiting for payment, overdue, paid, cancelled). Invoice numbers look like `NQ-2026-000001`. The company administrator chooses the period and can end the subscription at the end of the paid period (it asks first) and continue it again.
- **Payments are recorded by the super administrator** (*Record payment*: bank transfer, cash, card or other, and an optional short reference such as a transfer number). *Cancel invoice* needs a reason. The step that records a payment is the same one a card gateway will call later; **no card or bank detail is stored anywhere** and there is no gateway in this phase.
- **When a company has not paid** (after the trial, or after a paid period, plus the grace days): its company administrator, fleet manager, representative and workshop staff can still **open and read everything**, sign in and change their own account (the first three can also use the Subscription page; workshop staff have no such page and only see the refusal sentence), but every **change is refused** with the answer *402 Payment Required* and a sentence in English or Arabic. The drivers' apps, the super administrator and every other company are **never** paused, so trips keep being recorded.
- **A banner on every page** for the managers of a company, only when something needs attention: the trial ends within 7 days, the subscription is set to end, the invoice for the next period is ready, a payment is overdue (with the days left), or changes are paused. It has a button to the Subscription page.
- **API** (all need sign-in; roles in brackets): `GET /api/v1/billing/status` (super administrator, company administrator, fleet manager, representative), `GET /api/v1/billing/invoices` (super administrator, company administrator, fleet manager), `PUT /api/v1/billing/plan`, `POST /api/v1/billing/cancel`, `POST /api/v1/billing/resume` (super administrator, company administrator), `GET|PUT /api/v1/billing/config`, `GET /api/v1/billing/companies`, `PUT /api/v1/billing/companies/{id}`, `POST /api/v1/billing/invoices/{id}/mark-paid`, `POST /api/v1/billing/invoices/{id}/void` (super administrator only). Choosing a plan, cancelling, continuing or changing a company while billing is switched off is answered *409 Billing is not switched on.*
- **Database**: migration `0010` adds `billing_config` (one row), `company_subscriptions` and `billing_invoices`; no existing table is changed. A company's subscription and invoices go when the company is deleted.
- **Audit**: `billing.config_set`, `billing.company_set`, `billing.plan_set`, `billing.cancel`, `billing.resume`, `billing.invoice_paid`, `billing.invoice_void`, with who, which company and what changed (the setting names and amounts, the invoice number and total). The free-text payment reference is **not** copied into the audit trail.

#### Good to know
- **Where a company stands is worked out from stored facts and the time now** (`backend/app/billing_logic.py`, no clock of its own, tested with fixed dates), so it is right even if nothing ran in between. Invoices are issued the first time somebody opens the page or a company is listed (no new background job).
- **A company's trial starts on the later of the day it was created and the day billing was first switched on** (a company that existed before billing is not charged for the time before it); its end date is stored the first time it is needed, and the first switch-on date is never moved. Switching billing off lifts every pause at once and the stored dates keep running; switching it on again gives no new trial.
- **The price is for the vehicles a company has on the day the invoice is issued.** There is no proration: a vehicle added in the middle of a period is counted on the next invoice. Invoice numbers are unique but **not guaranteed gapless**.
- **These are payment requests, not tax invoices** (no ZATCA e-invoicing fields); the page says so. If a legal tax invoice is needed, it is a separate piece of work.
- A company that stayed paused for a long time is brought back with *Start billing again from today* (open invoices are cancelled and a new one is issued for the period that starts now; the company has the grace days to pay it). See `docs/OPERATIONS.md` section 13.
- Billing is deliberately **not** rate limited (a locked-out manager must always be able to open it); the changes are by a handful of people and every one is audited.

#### Tests
- `backend/test_billing_logic.py` (the rules with fixed dates), `test_billing_contract.py`, `test_billing_postgres.py` (see `docs/DEVELOPMENT.md`); `web/tests/billing.test.ts` (words, amounts, banner, checks); `web/scripts/check-billing.mjs` (workflow "Web UI in a real browser": 98 checks on desktop and phone width in real Chrome, including a stale answer, the refusals, asking first, the banner and Arabic; two broken runs must fail).

### Phase 8.5: individual and company accounts

#### Added
- **Every account is a company or an individual.** A company is a business: its drivers belong to a site or department and several managers can work in it. An individual is a person with their own vehicles and drivers:
  nothing about sites or departments is asked. Only a super administrator creates an account and chooses the type; every account that exists today stays a **company**.
  - **Add account** (Companies tab): choose *Company* or *Individual* (one sentence under the choice says what differs); the name field reads *Company name* or *Full name*. The accounts list has a **Type** column
    with a badge and a count in its heading ("3 companies · 2 individuals").
  - **Edit account**: the editor has an **Account type** field (super administrator). It is sent only when it was changed, and the change is recorded in the audit trail (`company.update`, detail `account_type`);
    creating records `account_type` in `company.create`.
  - **Drivers.** Adding a driver to an individual's account no longer asks for a *Site / Branch* (the server stores it empty); a company's driver still needs one of 2 or more characters. Historical tracking leaves
    out its *Site / department* filter for an individual.
- **Database.** Migration `0008` adds `companies.account_type` (`'company'` or `'individual'`, never empty, default `'company'`, checked by the database).
- **API.** `POST /api/v1/companies` takes `account_type` (default `company`); `GET /api/v1/companies` and `PATCH /api/v1/companies/{id}` carry it; `POST /api/v1/drivers/onboard` makes `site_name` optional for an individual.
- Tests: `backend/test_account_type_postgres.py` (CI, real PostgreSQL), `backend/test_account_type_contract.py` (source: model, migration, schemas, the site rule on both sides, web screens, CI pins) and
  `web/tests/account_type.test.ts` (the helper behind the screens). CI migration jobs expect head `0008`; probe revisions start at `0009`.

#### Not changed
- Everything an account owns (vehicles, drivers, trips, scores, reports, logos, settings) works the same for both types. There is no self-sign-up: accounts are still created by a super administrator.

### Phase 10.2: make, model and year are drop lists on the vehicle page

#### Changed
- **The vehicle page (add and edit) now asks in this order: Vehicle type (Light / Heavy), Make, Model, Model year.** Make and model were one free-text box; they are now two drop lists, and the lists follow the type:
  *Light* shows the makes of cars, SUVs, pickups and vans (about 150 makes, 3,000 models); *Heavy* shows the makes of trucks, tractor units, tippers, mixers, buses and coaches (about 97 makes, 1,000 models). A make can be in both
  (a Toyota Hilux is light, a Toyota Coaster is heavy). Choosing a make fills the model list with that make's models; choosing another make starts the model again.
- **"Other (not in the list)"** ends the make list and the model list. It opens a box to type the name (make up to 50 characters, model up to 69), so a make or a model that is not in the lists never stops anybody from saving a vehicle.
- **Model year** is a drop list from 2040 down to 1990, with **Not available / other** (no year). A vehicle that already has a year outside 1990-2040 keeps it as one more choice. The server still accepts 1900-2100.
- **Changing the type never changes the name.** If the other list has no such make or model (a Ferrari under Heavy, a Hilux under Heavy) it is kept as typed text under *Other*.
- **An older vehicle is never refused for its name.** A vehicle stored with any text that is not exactly "make model" of the lists (for example "toyota camry 2020 white") is shown as typed text and is not rewritten, and not even sent again, unless the person changes the make or the model.
- English and Arabic, right-to-left, phone width: all checked in real Chrome.
- Nothing changes in the API, the database or the apps: the vehicle is still stored as one text, `make_model` ("Toyota Hilux"), and the same `year` number.

#### Added
- **`ops/vehicle_catalog/`**: how the lists are made and kept. `light.txt` and `heavy.txt` are the hand-kept lists (one line per make); `third_party.json` adds cleaned names from two open data sets (both MIT licensed, credited in
  `THIRD_PARTY_LICENSES.md`); `build_catalog.py` merges them into `web/src/vehicleCatalogData.ts` (42 KB). To add a make or a model: edit the text file, run `build_catalog.py`, commit both.
- The lists are **not** every vehicle ever made. No free data set covers all makes and models in the world, light and heavy, so the heavy and Chinese-market lists are hand-written and *Other* covers the rest.

#### Tests
- `web/tests/vehicle_catalog.test.ts` (plain Node): the lists are big enough, the makes used in the Gulf are in the right list (light vs heavy), well-known models are there, every name is clean and fits the 120 characters the server stores, no
  duplicates, every make and model survives the trip to the stored text and back, the year list, and changing the type never changes the name.
- `web/tests/vehicle_form.test.ts` updated: what is refused (a make, a model, a typed name, 120 characters in all) in English and Arabic, an older vehicle opened and not touched is never refused, what is sent when adding and editing.
- `backend/test_vehicle_catalog_contract.py` (source): the generated file equals what the builder makes from the lists, the open data is credited with its licence, the page asks in the right order and each list ends with *Other*, and what is stored is still one text.
- `web/scripts/vehicle-form-harness.jsx` / `check-vehicle-form.mjs` (workflow "Web UI in a real browser"): the real page in headless Chrome picks a type, a make, a model and a year, types an *Other* make and model, switches the type, opens an older vehicle name, in Arabic and at phone width; the two deliberately broken runs still fail their own checks.

### Phase 8.8: one page to add and to edit a user

#### Changed
- **"+ Add user and send invitation" opens the same page as editing a user.** Before, adding was a small form inside the Users list (three boxes, its own state) and editing was a second page with its own boxes and
  rules. Now there is **one** page (`UserEditPage`) and one set of rules (`web/src/userFormUi.ts`).
  - *Adding*: the page says "Add a user", the company the top bar has selected is shown and cannot be changed here, the name and the e-mail start empty (company admin or fleet manager, as before), and
    **Create user + Send invitation** stays closed until something is entered. The name (2 to 160 characters) and the e-mail are checked in words before anything is sent, a refusal from the server (for example
    "Email already exists") is shown on the page and what was typed stays, and **Cancel** asks before typing is thrown away ("Discard this new user?"). A new user has no status box and no two-step section, because
    nothing exists yet.
  - *Editing*: as before (same boxes, same rules, same words); a platform administrator is still sent with no company.
  - *Both*: English and Arabic (right-to-left); "Resend invitation" for a pending user is unchanged.
- **Dead code removed from the dashboard:** a second, older "create user" form and "send invitation" form that no screen used any more (their state and handlers in `App.tsx`).
- Nothing changes in the API or the database: the page sends exactly the fields `POST /api/v1/invitations` and `PATCH /api/v1/users/{id}` already accept.

#### Tests
- `web/tests/user_form.test.ts` (11 tests, plain Node): the roles, the company rule, the e-mail check, what counts as a change, every refusal in English and Arabic, what is sent when adding and when editing, the wording.
- `backend/test_user_one_form_contract.py` (source): what adding sends equals the server's `InvitationIn`, what editing sends equals `UserEdit` (never an e-mail), the limits and roles equal the server's, the old inline form and
  its dead helpers are gone, only a super administrator (the only one who sees the Users tab and may invite) gets the button, and the browser workflow runs the check below.
- `web/scripts/check-user-form.mjs` (workflow "Web UI in a real browser"): the real page in headless Chrome on a desktop and a phone; two deliberately broken runs (a box far too wide, the wrong company handed to the page) must fail their own checks.

### Phase 8.4: one trip dialog for Historical tracking

#### Changed
- **Historical tracking has one list and one window instead of three blocks.** The *Recorded journeys* list with its map, the *Journey playback* bar and the *Detailed trip register* table are gone. In their place:
  - **One trips table** (a card per trip on a phone). Columns: trip, driver, vehicle (with LV/HV), start, stop (Saudi time), duration, distance, max speed, events, status. Press a column title to sort (press again to flip);
    the search box moved into it; **Play filtered trips** is in its header. A click on a row, Enter on the trip number or **Open details and route** in the three-dot menu opens the trip; the menu also has **Delete trip**
    (administrators, finished trips only). The filters, the report period and the custom date range above it are unchanged.
  - **One trip dialog** with the trip's facts on one side and the map on the other (the map on top on a phone, the whole window full screen). Facts: start, stop, duration, distance, max and average speed, safety events, GPS points.
    A **timeline** lists the start, every safety event in time order (with its value and Saudi clock time) and the stop. Also in the dialog: previous / next trip (follows the table's order), **Export KML**, map layers,
    **compare with other trips** (up to eight, as before), **Play all N trips** (the filtered trips one after another, oldest first, with "Stop" and how far it is), delete an event and delete the trip (same typed trip number and reason as before).
    The map keeps its own play / restart / speed controls for the trip on screen.
  - It says what is happening: a loading note while a slow route arrives (the facts already known stay on screen), "The route could not be loaded", "No GPS readings were recorded for this trip", and a trip still running shows "In progress" and cannot be deleted.
  - It behaves like a proper window: Esc closes it, Tab stays inside it, the page behind is inert and does not scroll, focus goes back to the trip that was opened, a press on the dark area closes it, Arabic is right to left.
- **Values are read the way the configuration screen shows them.** Harsh acceleration, braking and cornering are shown in km/h/s (the server keeps m/s²; the screen and the old map popup already used km/h/s), speeding in km/h,
  and the length of a speeding session in minutes and seconds. Event names are readable in English and Arabic for every kind the server stores (the two "speeding session" kinds were unnamed before).
- The old note "Route limited to the last 10,000 points" said *last*; the server returns the **first** 10,000 points, and the dialog now says so.
- `TripLiveMap` can draw just the map (`fill`) for the dialog; the stacked block is still there for any other use. The map frame is still a sandbox that can run scripts and nothing else.

#### Removed
- About 12 KB of CSS that styled the three old blocks (and some classes that were already unused).

#### Tests and checks
- `web/src/tripDialogUi.ts` (no imports, tested in plain Node) with `web/tests/trip_dialog.test.ts`: event names and units, durations, Saudi time, timeline order, next / previous, the play-all order, sorting, the comparison limit.
- `backend/test_web_trip_dialog_contract.py` (source contract, mutation-checked): the dialog names exactly the event kinds the server can store; harsh values use the same factor as the configuration screen; the three old blocks do not come back;
  the dialog and table never fetch; the routes the screen calls exist; deleting keeps its safeguards (typed number, reason, never an active trip, role from the sign-in); modal behaviour; the same comparison limit; the CI step exists.
- `web/scripts/check-trip-dialog.mjs` in the "Web UI in a real browser" workflow: the real table and dialog in headless Chrome against eleven made-up trips, at desktop and at phone size, in English and Arabic, and as a person who may not delete
  (about 70 checks per run), plus three deliberately broken runs (Esc swallowed, the map under the details, a tile too wide) that must fail their own checks. `NQ_SCREENSHOT_DIR=/folder node scripts/check-trip-dialog.mjs` takes pictures instead.
- CI: the rclone version in the backup drill is no longer piped into `head` (a "broken pipe" made that step fail by chance under `pipefail`).

### Dependabot: bundler pair together, Python upgrades on purpose

#### Changed
- **Vite and `@vitejs/plugin-react` are one Dependabot group.** Vite 8 only works with plugin-react 6, and plugin-react 4 stops at Vite 6, so each alone failed the web build (PR #59 was exactly that). They now arrive
  in one pull request, with a lock file made by Dependabot, so CI says whether the dashboard builds on the new bundler.
- **Python minor and major updates are ignored for the backend image.** The backend lock file has SHA-256 hashes made for one Python and CI uses the same one, so a lone base-image bump (PR #54, 3.12 to 3.15) fails
  `test_lock_files.py` by design. Moving to a new Python is a listed manual step in `docs/DEVELOPMENT.md`. Patch updates still arrive.
- Test: `backend/test_dependabot_config.py` pins both rules and that the Dockerfile, the lock file, CI and the security workflow agree on the Python version.

### Phase 8.3: event values per vehicle class (LV light, HV heavy)

#### Added
- **Apply event values to light vehicles, heavy vehicles, or both.** In *Safety & Event Configuration* > *Driving event thresholds* a new **Apply these values to** choice (All vehicles /
  LV / HV) decides who the saved values are for: the speeding limit, harsh acceleration, harsh braking and the two severe ("aggressive") values. The screen lists the values in
  use for LV and HV and whether each has values of its own or follows the company-wide ones.
  - **All vehicles**: sets the company-wide values and makes both classes follow them again (any LV/HV values are removed). This is also what an old client that sends no choice does.
  - **LV only / HV only**: writes the values of that class only. The company-wide values and the other class stay as they are.
- **Where the values are used.** Everywhere a limit or a harsh value is applied, the class of the vehicle decides:
  - the phone's driving policy (`/api/v1/mobile/driving-policy`) carries the values of the class of the vehicle the driver holds; a driver without a vehicle gets the company-wide values.
    A hand-over to a vehicle of the other class changes the values and so the policy version; the phone applies it at its next policy check. Drivers whose values do not change keep their version;
  - the server's check of every GPS sample and of events sent by the phone, per the trip's vehicle;
  - speeding "excessive" classification and speeding duration in every score and report (driver score, risk list, monthly report, daily RAG and the other concept reports, scheduled CSV reports),
    per trip: one report can hold light and heavy trips, and each is judged by its own limit.
- **API.** `GET /api/v1/fleet/settings` adds `classes` (`LV` and `HV`: the values in use and `own`); `PUT /api/v1/fleet/settings` takes `apply_to` (`all` by default, `LV` or `HV`) and the audit row
  records it. `GET /api/v1/fleet/driving-policy/ack` adds each driver's `vehicle_class`.
- **Database.** Migration `0007` adds `company_class_thresholds` (one row per company and class, with value checks, removed with the company). A company without LV/HV values behaves exactly as before.
- Tests: `backend/test_class_thresholds_postgres.py` (CI, real PostgreSQL), `backend/test_class_thresholds_contract.py` (source, including a guard that nothing reads the single company-wide
  speeding limit any more) and `backend/test_speed_limits_units.py` (the per-trip limit helper). CI migration jobs expect head `0007`; probe revisions start at `0008`.

#### Not changed
- The excessive-speed margin, the score weights, the event on/off switches and the GPS quality conditions stay company-wide. Geofence speed zones keep their own limits.

### Phase 8.2: vehicle class, LV (light) or HV (heavy)

#### Added
- **A class on every vehicle.** The Add vehicle form and the vehicle editor have a **Vehicle class** choice: **LV** (light vehicle) or **HV** (heavy vehicle). The vehicle list shows it
  as a badge and can be filtered by it; the Live Tracking card shows the badge next to the plate; the live snapshot carries `vehicle_class`.
  Every vehicle that exists today becomes **LV**; change the heavy ones in the editor. A new vehicle is LV unless HV is chosen.
- **API.** `POST /api/v1/vehicles` takes `vehicle_class` (default `LV`); `PATCH /api/v1/vehicles/{id}` can change it (company admin and super admin, as for the other fields); any other value,
  and an empty value on edit, is refused with 422. Creating a vehicle and changing its class are written to the audit trail with the class (it decides which event values apply to the vehicle).
- **Database.** Migration `0006` adds `vehicles.vehicle_class` (`NOT NULL`, default `LV`, with a check that only `LV` or `HV` is stored) and deletes the stored live-share rows left by the feature
  removed in Phase 8.1 (R10).
- Tests: `backend/test_vehicle_class_postgres.py` (default, choosing HV, changing, bad values, roles and company separation, the database rule, audit, live snapshot; CI "Backend tests" job,
  Postgres files) and `backend/test_vehicle_class_contract.py` (source: model, schema, migration and web agree). The CI migration jobs now expect head `0006` and probe revisions start at `0007`.

#### Changed
- The startup backfill of missing tyre schedules reads only the three vehicle columns it needs (id, company, odometer) instead of whole vehicle rows, so an application start never depends on a newer
  vehicle column. (CI starts the API with migrations switched off on a database that is behind; reading the new class column there failed.)

This only adds the field. Applying different event values to LV and HV (speeding limit, harsh braking and so on) is the next step.

### Phase 8.1: live-location sharing removed

#### Removed
- **"Share link" in Live Tracking.** A manager could create a link that showed one vehicle's position to anyone who held it, for up to 60 minutes. The feature is gone:
  the create, list and revoke routes, the public no-login route `/api/v1/public/live-share/{token}`, the public page opened by `?live_share=`, the "My active sharing links" list and the
  expiry choice. The vehicle card now has one button, **Request position** (ask the driver's phone for a fresh position), which is unchanged. The public route is gone, so the
  public surface is smaller. Links already created stop working immediately; their stored rows are deleted by the next database migration (see docs/compliance/RETENTION_SCHEDULE.md, R10).
- Tests: `backend/test_live_share_removed.py` (source-level: no live-share code in the backend or web, no public route in live tracking, the Request position button is still there);
  `test_security_guards.py` no longer lists the public route or the two audited handlers.

### Phase 7.4: the vehicle's papers stay with the vehicle

#### Changed
- Everything recorded about a vehicle (battery, tyres, oil, spark plugs, with invoices and warranty cards) already belonged to the **vehicle**, not to the driver who recorded it: whoever
  the vehicle is linked to sees the whole history, warranties and reminders. The **invoice and warranty photos** did not: only the driver who recorded a record could open its files, so a
  driver who received the vehicle saw "Invoice attached" and could not open it. Now the driver linked to the vehicle **opens the files of every record on it**, including those
  made by earlier drivers and by managers (`GET /mobile/service-records/{id}/attachments[/{file}]`); the driver app shows **View invoice and warranty files** on every record that has
  files. A record voided by a manager closes its files to drivers too. A driver who returned the vehicle loses all access (the history follows the link, which the hand-over moves).
- Unchanged on purpose: a driver **adds** files only to records he made himself (so nobody attaches papers to somebody else's record; a manager does that), and the earlier driver is
  never named in the history the next driver sees.
- A **PDF** (managers may upload PDFs) cannot be drawn in the driver app: it says so and points to the dashboard. Photos show in the app.
- Tests: a PostgreSQL test simulates the hand-over (record by driver 1 and by the manager, the vehicle moves to another driver, he sees and opens everything, adds only his own, driver 1
  has nothing, a void closes the files, another vehicle's driver still gets 404, nothing was deleted); Flutter tests for the button, the photo and the PDF notice; contract test updated.

### Phase 6.5a: message inbox and phone notification in the driver app

#### Fixed
- **Drivers received nothing from the manager's Messages tab or "announce best driver".** The server side (inbox routes) and the dashboard were merged, but the driver app had no inbox
  and no code to fetch or announce messages (the planned step 6.5 was not built). A test on a real phone showed it.

#### Added
- **Messages** button on the driver's home screen, highlighted with the number of new messages ("Messages (2 new)"), opening the **inbox**: newest first, category, new mark, meeting time,
  sender and date, tap to open (marks it read), mark all as read, refresh. Plain text only (nothing is interpreted as a link). English, Arabic and Urdu.
- **A phone notification for each new message**: the app checks every minute while it is open and whenever it comes to the front; the tracking service checks every 2 minutes (and
  25 seconds after it starts), so a notice appears even when the app screen is closed as long as the service is alive. One message is announced once (the newest announced message is
  remembered per driver in the secure storage, nothing else is kept). More than three at once become one "N new messages" notice; a driver who has just installed the app is told only
  about messages from the last 24 hours.
- Tests: `driver_app/test/driver_inbox_test.dart` (what is announced and when, the check against a fake server, the page, the layout at five widths x four font sizes x three languages;
  run by "Driver app analyze") and `backend/test_driver_inbox_contract.py` (10 source-contract tests: routes and parameters equal the server's, the screen and the tracking service both
  check, both login paths start the polling, one notice per message and per driver, notification ids do not collide, the file is copied and analyzed by every build).

#### Known limits (no push service yet)
- Without Firebase (Android) or Apple push (iOS) a message cannot reach a phone that is **off or offline**, or one where the system has **stopped the app and its tracking service**
  (some Android makers do this to save battery), and **an iPhone with the app closed** gets it only when the app is opened. The Messages tab already shows each manager which phones
  fetched and opened each message. Real push needs a Firebase project (and an Apple push key) set up by the owner; see `docs/IOS.md`.

### Phase 7.3: "Periodic maintenance" in the driver app

#### Added
- **Periodic maintenance** button on the driver's home screen, **next to** "My Vehicle · Receive / Return" (side by side; stacked on a very narrow phone) and also in the settings tab.
  Inside, in one place: the vehicle (plate, model, current odometer), the two buttons **New battery · invoice / warranty** and **New tyres · invoice / warranty**, the **warranties**
  (active, ending within 30 days, expired), the **service reminders** (engine oil, spark plugs, gearbox oil, tyres: next due, remaining km, status) and the whole **service history**.
- **New battery / New tyres form**: the **current odometer** (refused on the phone if lower than the recorded reading), the date, an optional **warranty in months**, a short note
  and up to **3 photos** (invoice, warranty card) from the camera. Saving without a photo is allowed after a question; the record then shows **Needs invoice** and the driver can
  **add the invoice later** from the same page (only to records he made himself; he can also look at his own files). Saving moves the vehicle's odometer up on the server and the
  home screen reads it again.
- Online only, like the handover: nothing is saved on the phone, the camera's temporary file is deleted as soon as it is read, photos stay in memory until the server has them.
  English, Arabic and Urdu; right-to-left.
- Tests: `driver_app/test/vehicle_maintenance_test.dart` (the rules and words, the page and the form with a fake server and camera, and the layout at five widths x four font sizes x
  three languages; run by "Driver app analyze"), `backend/test_driver_service_records_contract.py` (10 source-contract tests: the routes, limits and kinds equal the server's, nothing is
  stored on the phone, the buttons sit next to the handover button) and the file added to every copy / analyze list (Android debug and release builds, the iOS project action, CI).

### Phase 7.2: invoices and warranty in the web dashboard (Maintenance)

#### Added
- **Maintenance → Invoices and warranty** (managers: super admin, company admin, fleet manager; no new sidebar group). Pick a vehicle in the Maintenance panel, or leave it empty for the whole company:
  the history of every service with its odometer, date, **warranty** (active, ending within 30 days, expired), who recorded it (the driver or a manager) and how many files it has.
  Chips count what needs action; **Need an invoice** filters the battery and tyre records that have no invoice yet.
- **Record a service** done without the driver (battery, tyres, oil, spark plugs, gearbox oil) with the odometer at the service, the date, the warranty (months or an end date), a short note,
  the driver (optional) and the invoice or warranty card. The form stops what the server refuses (an odometer above the vehicle's recorded one, a future date, a text file) before anything is sent.
- **Add an invoice later** to a record that has none (for example one the driver recorded without a photo); **view** a photo or **download** a PDF (fetched with the login token, never a plain link).
  A phone photo is made **smaller in the browser** (JPEG, 950 KB or less) before it is sent; a PDF over 950 KB is refused with a clear message.
- **Void** a wrong record with a written reason: it stays in the history (shown with "Show voided"), is never deleted and the maintenance reminder is not moved back.
- English and Arabic (right-to-left), phone width (the table scrolls sideways, the form is one column).
- Tests: `web/tests/service_records.test.ts` (12 rules tests in plain Node, mutation-checked), `backend/test_web_service_records_contract.py` (11 source-contract tests, including that the web limits equal the server's),
  and `web/scripts/check-service-records.mjs` in the "Web UI in a real browser" workflow: the real component in headless Chrome against a fake server, 77 checks at desktop and at phone width, with three
  deliberately broken runs (a photo that is not made smaller, voiding that changes nothing, a line of text that is too wide) that must fail their own checks. `NQ_SCREENSHOT_DIR=/folder node scripts/check-service-records.mjs` saves pictures of each stage.

### Phase 7.1: battery and tyre invoices with warranty, and the vehicle's service history (backend)

#### Added
- **Service records** (`vehicle_service_records`, `vehicle_service_attachments`, migration `0005`): one history per vehicle of every service done: engine oil,
  spark plugs, gearbox oil, **tyres** and **battery**, each with the odometer reading, the date, an optional **warranty** (months or an end date; its status is
  none, active, expiring within 30 days, or expired), a short plain-text detail and up to six files (the **invoice**, the warranty card; JPEG, PNG or PDF,
  at most 950 KB each, checked by their own bytes and stored in the database with a SHA-256, like the handover photos).
- **Driver** (`/api/v1/mobile/service-history`, `POST /mobile/service-records`, `.../attachments`): for the vehicle he is linked to, the driver sees the whole history and
  the maintenance schedules, and adds a **new battery** or **new tyres** with the **current odometer** (never lower than the recorded one; the vehicle's odometer moves
  up to it). New tyres restart the tyre schedule. A record without an invoice is flagged (`needs_invoice`) and the invoice can be added later. The driver sees no names
  and only the files of the records he recorded himself.
- **Manager** (`/api/v1/service-records`): records a service done without the driver (any vehicle of the company, any kind, the odometer at the service, never above the
  vehicle's recorded odometer), attaches an invoice or warranty card to any record, downloads files, and **voids** a wrong record with a written reason (kept, hidden
  from the driver; the maintenance schedule is not moved back). Rate limit `service_upload`: 10, then 3 per minute.
- The existing "service done" confirmation in the driver app now also adds a history record.
- A vehicle that has service records cannot be deleted, and the permanent company deletion preview counts the records and files.
- The audit trail records the kind, the vehicle, the odometer and the number of files, never a file or the typed text.
- Documentation: data inventory, retention proposal R19 (while the vehicle is in the fleet + 24 months, or longer if your accountant requires it) and its decision row.

#### Not included yet
- The driver app page "Periodic maintenance" (next pull request). The manager screen is Phase 7.2. History before this release is limited to the last
  service of each schedule: earlier confirmations left only an odometer note.

### Phase 6.4: printable driver certificate (web)

#### Added
- **Certificate** for ranks 1 to 3 and for most improved: on the Driver Recognition tab, a button under each podium card and "Open certificate / print" in the
  award's row menu. One **A4 landscape** page, **Arabic and English together**, with **the company's own logo** (the one set under Companies for the driver
  app) and the company name, the driver's name (any script; the type steps down for long names, at most two lines), the month, the score with its
  direction (out of 100, or lower is better with Flexible RAG), the certificate number and a signature line for the fleet manager. Gold, silver, bronze and
  teal ("most improved") colours; no logo set means no logo, never a broken image.
- **Print / Save as PDF** button: the browser's print window with the paper already A4 landscape and no margins; the toolbar and the page behind are not printed.
  Esc closes the dialog and the focus returns to where it was; on a phone the certificate is scaled to fit the screen.
- A revoked award has no certificate (the menu item is disabled and opening re-checks).

#### Checked
- `web/scripts/check-certificate.mjs` (in the "Web UI in a real browser" workflow): the real component in headless Chrome. It measures four certificates (English,
  Arabic, a very long Arabic name, no logo), checks the dialog (focus, Esc, a phone-sized window) and **prints to PDF**: exactly one A4 landscape page, with the
  driver, number and title in the text and without the toolbar. Controls (a broken name line, something tall in the printed area) must fail the same checks.
- Node tests for the certificate wording, tone and name sizing; contract tests for the manager-only wiring, the logo, the print rules and the workflow.

#### Not included
- Public verification of a certificate number by a third party (it needs an unauthenticated route with its own throttling and a decision on what it may
  reveal) and the shareable card inside the driver app: next steps.

### Phase 6.3: Messages and Driver Recognition tabs (web)

#### Added
- **Messages** tab (📣, Fleet group): write a message (announcement, advertising, meeting, recognition or other), choose **all drivers**, **chosen sites** or
  **chosen drivers (or one driver)**, see how many drivers will receive it before sending, optionally add a meeting time and an expiry, confirm, send.
  A table shows every message with how many drivers it reached and how many read it; the row menu opens the per-driver delivery list or retracts the
  message. Drivers who are active but have no app account are counted and shown, so nobody assumes they were reached. Plain text only.
- **Driver Recognition** tab (🏆, Safety group): pick a month, review the ranking with the reason next to every driver who does not qualify, remove a driver
  (written reason) or put the driver back, see the most-improved drivers, and publish (the screen sends the fingerprint of what the manager saw and says
  why publishing is not possible yet). After publishing: podium with certificate numbers, honour roll, revoke an award (written reason), and the
  **best-driver announcement**: an editable text, to all drivers or to the winners only, sendable at any time and more than once. When a winner asked
  not to be named, the screen says so and the text names nobody.
- Both tabs are for super admin, company admin and fleet manager only (hidden in the sidebar and refused when rendering); the guided tour keeps its six groups.
- Node tests for the screens' rules (`web/tests/ui_logic.test.ts`, 11 cases, run by the Web job with plain Node) and a source contract test
  (`backend/test_web_messages_recognition_contract.py`: every request the screens make is a real route, manager-only, confirmations and written reasons,
  plain-text display, both languages).

### Phase 6.2: monthly driver recognition (backend)

#### Added
- **Monthly ranking of the drivers of a company** from the figures of the monthly fleet report (`GET /api/v1/recognition/preview?month=2026-10`), using
  the company's own score model: higher is better with the 100-point score, **lower is better with Flexible RAG**. A driver needs at least **300 km**
  and **8 active days** in the month (or the company's own scoring minimum if that is higher), must be active and have a score. Drivers who do not
  qualify stay in the list with the reason (distance, active days, inactive, no score, excluded).
- **Fair ties**: equal rounded scores are separated by the exact penalty; drivers who are still equal **share the rank** (1, 1, 3); more kilometres do not
  win a tie.
- A manager can **remove a driver from a month's ranking with a written reason** before publishing, and put the driver back.
- **Publishing** (`POST /recognition/{month}/publish`): only from the 3rd of the next month (late-synced trips), only with the fingerprint of the ranking the
  manager reviewed (refused with 409 if the figures moved), once per month. The result is frozen together with the rules that were applied.
- **Honour roll** (top ten, ties share the last place), **certificates for ranks 1 to 3** and for **most improved** (largest drop in penalty against the
  driver's own previous month, at least 10 %, both months eligible), each with a random certificate number `NQ-XXXX-XXXX-XXXX`.
- **Revoking** an award needs a reason; the record stays, the award disappears from the drivers' screens.
- **Announce the best driver** (`POST /recognition/{month}/announce`) whenever the manager wants, to all drivers or to the winners only, as a message in the
  drivers' inbox. The default text is English, Arabic and Urdu and can be edited (`GET .../announce-draft`).
- **Drivers**: `GET /api/v1/mobile/recognition` (latest honour roll, months, own awards with certificate number) and `.../{month}`. A driver can **hide their
  name** from the other drivers (`PUT /mobile/recognition/preferences`); managers always see names. A winner who hid their name is not named in the
  message to everybody and is told personally.
- Migration `0004` (`recognition_periods`, `recognition_awards`, `recognition_exclusions`, `driver_recognition_prefs`). Audit rows for exclude, include,
  publish, revoke, announce and the name choice never contain names, reasons or message text.
- Tests: `test_recognition_logic.py` (44 cases, no server needed, mutation-checked) and `test_recognition_postgres.py` (end to end from trips and events).

#### Changed
- The CI job **Migrations** expects revision `0004` and uses `0005` for its throw-away revisions.

#### Not yet included
- The screens (manager "Recognition" tab, certificate and card rendering with each company's logo, the driver's honour-roll screen) and the public
  certificate check come next. Prizes are the company's own policy and are not handled by the product.

### Phase 6.1: messages from managers to drivers (backend)

#### Added
- **Managers can send a message to drivers**: to all drivers of the company, to one or more sites, to chosen drivers or to a single driver. A message
  has a title, a text, a category (announcement, advertising, meeting, recognition, other), an optional meeting time and an optional expiry.
  Sending is for company admins and fleet managers (`POST /api/v1/announcements`); the sender first asks `GET /api/v1/announcements/audience` for the
  sites and the drivers who can receive a message (active, with an app account).
- The list shows, per message, how many phones fetched it and how many drivers opened it; the detail shows this per driver. A message can be
  retracted (hidden from the drivers, record kept).
- Drivers get an inbox (`GET /api/v1/mobile/inbox`, `after_id` for polling, `POST .../{id}/read`, `POST .../read-all`). A driver sees only their own
  messages and never who else received or read them.
- Plain text only: control characters and text-direction override characters are removed, nothing is interpreted as HTML or as a link. The audience
  is fixed when the message is sent. Choosing a driver of another company, or one who cannot receive, is refused and nothing is stored.
- Rate limit `announce` (10, then 0.05 per second per user), documented in `docs/OPERATIONS.md` section 7.
- Migration `0003` (`announcements`, `announcement_recipients`). The audit trail records send and retract with the category, the audience kind and the
  number of recipients, never the text. `docs/compliance/DATA_INVENTORY.md` and `RETENTION_SCHEDULE.md` (R17, proposed 12 months) list the new data.
- Tests: `test_announcement_logic.py` (50 cases, no server needed) and `test_announcements_postgres.py` (22 end-to-end cases, run by CI).

#### Changed
- The CI job **Migrations** expects revision `0003` and uses `0004` for its throw-away revisions.

#### Not yet included
- Screens (web "Messages", driver inbox) and the monthly best-driver recognition come in the following pull requests. Without a push service
  (Firebase / Apple), a phone fetches new messages while the app is open or running in the background; see the proposal in the project documents.

### Phase 5.9: iOS groundwork (driver and manager)

#### Found and fixed (by running the iOS build on a macOS runner, which nobody had done since Flutter changed its iOS template)
- **The iOS driver would have started but tracked nothing.** Flutter 3.41+ creates iOS apps with the UIScene lifecycle. The old app delegate
  replacement looked for a window that does not exist there, so neither the plugins nor the `nuqati/native_tracking` channel were ever registered.
  The app delegate now registers both from `didInitializeImplicitFlutterEngine`.
- **Every iOS permission check would have answered "denied"**: `permission_handler` needs its permissions listed in the Podfile; they now are.
- **iOS 13+ would have crashed the driver at start**: the background-service plugin's task id was not in `Info.plist`.
- **The app icon was 110 x 95 with transparency**; Apple needs a 1024 x 1024 opaque PNG. A clean redraw of the existing mark is included.
- `build-ios.yml` did not copy `nuqati_network.dart`; the iOS builds did not pass the manager's `MAPTILER_API_KEY` or the driver's
  `NUQATI_FALLBACK_API` that the Android builds pass.
- **The iOS driver app would have shown a blank screen at first launch** until the driver answered the notification dialog: the notification plugin asked for permission inside `initialize()`, which `main()` waits for before drawing anything (the simulator test hung on exactly this). The dialog now comes with the other permission requests in *Check tracking permissions*.
- Both apps: a switch or tick box inside a coloured panel (the manager's "Remember me", the driver's settings switches) could not show its tap ripple; Flutter's debug check reported it when the iOS smoke test opened the sign-in screen. The panels now wrap their content in a transparent `Material`. No visual change otherwise.
- Driver, *Check tracking permissions* on iOS no longer talks about Android battery settings or requests the Android-only battery permission.

#### Added
- `ops/ios/prepare_ios_project.py`: one script that prepares the generated Xcode project (Info.plist texts and background modes, bundle ids,
  Podfile macros, the UIScene app delegate with the CoreLocation recorder, Apple's privacy manifest). It stops with a message when Flutter's
  template is not what it expects. `backend/test_ios_prepare_project.py` runs it against the real generated files.
- `.github/actions/ios-project`: the single place all iOS workflows generate and prepare the project.
- **`ci-ios.yml`**: for pull requests that touch the apps, builds the driver and the manager for an iOS simulator, **starts them there** and runs
  `integration_test/ios_smoke_test.dart` (plugins registered, native channel answers, permission macros compiled in, sign-in screen reached).
- `build-ios.yml` builds either app (simulator and unsigned device build). **`release-ios.yml`** builds a signed app and uploads it to
  TestFlight, with automatic signing through an App Store Connect API key; nothing is stored in the public repository.
- `docs/IOS.md`: what exists and what is proven, the one-time Apple account setup step by step, how to release, a real-iPhone test checklist,
  App Store review notes, and the known limits.
- `backend/test_ios_workflows_contract.py`: the workflows, the smoke tests, the release secrets handling and the icon format.

#### Not verified / not done
- **Never run on a real iPhone.** Background tracking with the screen locked, the permission dialogs on a device, the camera and notifications
  need a TestFlight build and the checklist in `docs/IOS.md` section 5.
- **`release-ios.yml` has not run:** it needs your Apple Developer account (`docs/IOS.md` section 2). Its first run is its first test.
- No relaunch of the app after iOS ends it (significant-location-change monitoring); iOS never relaunches a force-quit app.
- App Store listing material (description, screenshots, privacy policy page, age rating) and a demo account for Apple's review.

### Phase 5.8: driver app layouts follow the phone

#### Fixed
- **The score ring (points with GREEN/AMBER/RED below) and the event cards no longer break on phones with a different screen.** They had
  fixed pixel sizes: a 154 px ring with a 59 px number, event cards exactly 124 px high, buttons exactly 50 px high. On a small phone, a
  phone set to a larger "display size", or any phone with a larger font, the number left the ring, the word below was cut off and the cards
  showed "overflowed" stripes. Now:
  - the ring takes about half the width it is given (132 to 220 px) and the number and word shrink to stay inside the circle, so even
    "100.0" fits; they follow the ring, not the system font;
  - tiles have no fixed height and every tile in a row is as tall as the tallest one, so a long Arabic/Urdu word makes the row taller
    instead of cutting the text; the number of tiles per row follows the width and the font size (live metrics, completed-trip metrics,
    event cards);
  - buttons grow with their text; the top bar title scales down instead of overflowing;
  - the system font size is followed between 85% and 135% (`nuqatiMinTextScale` / `nuqatiMaxTextScale` in `nuqati_adaptive.dart`).
    Above that, phones set to the "largest" font broke every screen; say so if you want a different limit.
- `build-ios.yml` did not copy `nuqati_network.dart`, which `main.dart` imports, so the iOS build could not compile.

#### Added
- `driver_app/nuqati_adaptive.dart` (the ring, the tile, the equal-height grid, the font-size limit).
- **Flutter layout tests in CI** (`driver_app/test/adaptive_layout_test.dart`, job "Driver app analyze"): about 550 cases render the ring and
  the tiles on 7 screen sizes (280 to 820 dp wide) x 6 system font sizes (0.85x to 2.0x) in English, Arabic, Urdu and a long-label set, and
  fail on any overflow, on text leaving the circle, on a tile leaving the screen, or on tiles of one row with different heights. A
  control case keeps the old fixed-height tile in the test and requires it to overflow, so the checks cannot silently stop measuring.
- `backend/test_driver_adaptive_layout_contract.py` (mutation-checked): main.dart uses the adaptive pieces, no fixed size comes back, and
  every workflow that builds the driver app copies every Dart file `main.dart` imports.

#### Not verified
- I could not see the phone this was reported on. The change covers every fixed-size place on the Home and Driving screens; the Settings
  tab and dialogs were not changed. Please check it on that phone after the next driver build and send a screenshot if anything is still off.

### Phase 5.7: driver app asks Google Play for updates

#### Added
- **In-app updates in the driver app** (Google Play In-App Updates API, the `in_app_update` package). At app start, when the app returns
  to the foreground and every few minutes while open (at most one real check every 6 hours), the app asks Play whether a newer build
  exists. A normal update downloads in the background after one Play question and a banner on the Home tab offers **Restart to update**
  (English, Arabic, Urdu). Play's blocking full-screen update is used only for an urgent release (priority 4 or 5, set through the Play
  Developer API) or when the phone has known about the build for 7 days. A driver who says No is asked again after 24 hours.
- **Never during a trip:** the check, the Play question, the banner and its restart button all wait until no trip is in progress.
- Android only; copies not installed from Play (test APKs) are ignored after one `APP_UPDATE_UNAVAILABLE` diagnostics line.
- App Diagnostics lines `APP_UPDATE_AVAILABLE / DOWNLOADED / RESTARTING / DECLINED / FAILED / UNAVAILABLE`, with versions, priority and
  days, so you can see which phones were offered which build.
- `docs/OPERATIONS.md` section 12: how to release, what drivers see, how to test, how to read the diagnostics.
- `backend/test_driver_in_app_update_contract.py` (mutation-checked): the decision table runs against the real Dart function, and the
  trip, Android-only, throttle, error-logging and three-language rules are pinned.

#### Not included
- Silent updates: Android does not allow them outside a managed (MDM) phone.
- A server-side minimum-version block, and phones on versions older than this one (they update through Play's normal auto-update until
  they have this build).
- The manager app (same change can follow).

**Needs a new driver release** to reach phones, and can only be tried on a copy installed from Play (internal testing track).

### Phase 5.6: GPS-gap diagnostics from the phone

Found by reading a real driver's App Diagnostics: a trip with 8 points over 15 minutes was a recording gap, and the log showed
the phone suspending the app for 14 minutes while the legacy monitor shouted `GPS_MONITOR_STALE_FIX` every 45 seconds.

#### Fixed
- **`GPS_MONITOR_STALE_FIX` no longer repeats every 45 seconds once native Android tracking is primary.** That watch belongs to
  the old Flutter GPS stream, which is deliberately never restarted when native tracking is primary, so it could only keep
  reporting a stale fix. It said nothing about the real tracker and hid the useful lines. It is silent now when native tracking
  is primary (the check was already in place for the capture timer, not for this one).

#### Added
- **The phone's own GPS timeline is uploaded to App Diagnostics.** The native recorder already kept a local record of GPS silence,
  suspension of the app by the phone, service restarts, screen on/off and "vehicle not selected" trip blocks, but it never left the
  phone. The driver app now copies a fixed list of those records into the diagnostics log with their real times
  (`GPS_NATIVE_*`, `TRIP_NATIVE_*`), up to 60 a minute, newest three days on first run. No Kotlin change, no backend change, no
  new permission.
- Privacy: only numbers, true/false and a few fixed words are copied; never a position, zone number, account or error message,
  and the noisy heartbeat lines stay on the phone. They show when the screen was on or off, which the existing diagnostics already
  hinted at (`interactive=...`); they are visible only to admins in App Diagnostics.
- `docs/OPERATIONS.md` section 11 explains how to read a trip with gaps and what to change on the phone.
- `backend/test_driver_gps_diagnostics_contract.py` (mutation-checked): the false alarm stays gone, the import runs before each
  upload and keeps its cursor, nothing is copied through from native text, and the codes fit the backend rules.

**Needs a new driver APK** on the phone before any of this appears; until then the old behaviour continues.

### Phase 5.5: three-dot row menus, Odometer inside Maintenance Alerts

#### Changed
- **Edit / Delete buttons in tables are replaced by one three-dot (⋮) button per row.** Press it to see the list of actions, then press
  the one you want. Companies, Users, Vehicles, Drivers, Maintenance schedules and scheduled-report subscriptions all use the same
  menu (`web/src/RowMenu.tsx`). Delete and deactivate are set apart at the bottom in warning colours. Nothing about who may do what
  changed: the same entries show for the same roles as before, and the same confirmations still run.
- The list is drawn on top of the page, so a table that scrolls sideways cannot cut it off; it opens under the button (flips up near the
  bottom of the screen) and lines up with the button's edge in both English and Arabic. Keyboard: Enter, Space or the down arrow opens it,
  arrows / Home / End move, Esc closes and returns to the button. Clicking the button or an action does not open the row behind it.
- **The Odometer page is gone from the menu; its three parts are tabs of Maintenance Alerts**: Current odometers, Odometer history and
  Record odometer reading (only for people who can manage maintenance). Nothing was removed from the data or the API.
- The tour's Maintenance step now says the odometer pages are inside Maintenance Alerts.

#### Added
- `backend/test_web_row_menu_contract.py`: static checks that every table uses the menu, the menu keeps its keyboard handling and its
  "drawn on top / never opens the row" rules, and Odometer is no longer a page of its own (each rule was mutation-checked).
- `web/scripts/check-ui-components.mjs` and the workflow **Web UI in a real browser**: the real menu and the real tour are mounted in
  headless Chrome, clicked and driven by keyboard at desktop and phone width, in English and Arabic, and their position on screen is
  measured. A control run with a deliberately broken menu must fail the same checks. It is a separate workflow file, so it does not
  touch `ci.yml`.

### Phase 5.4: first-login tour (English and Arabic)

#### Added
- **A guided tour for new users of the web app.** It opens once, right after a user's first sign-in, and highlights the side menu,
  the language switch, each menu group (Fleet, Safety, Maintenance, Reports, Administration), the account page and the replay
  button. English and Arabic (right-to-left), with a language switch inside the tour. It adapts to the role: only a super admin is
  told to pick a company first and sees the administration step; super admins and company admins also get the "driver cannot sign
  in" step. A **Tour** button in the top bar replays it at any time. Keyboard: Esc closes, arrow keys move (mirrored in Arabic).
  On a narrow screen, or when a step's target is not on screen, the step is a centred card instead of a spotlight.
- It is remembered per user and per browser (local storage), not in the database: a user on a new browser sees it once more.
  No new dependency and no database change.
- `backend/test_web_tour_contract.py`: every step has a title and text in both languages, every step target exists in the page,
  and every role named by a step is a real role.

### Phase 5.3: driver sign-in and password controls

#### Added
- **Sign out a driver's phone from the platform.** The server could already free a driver's phone reservation
  (`POST /api/v1/drivers/{id}/release-device-session`), but nothing in the web app called it, so a driver who lost the phone
  or reinstalled the app stayed locked out. The driver's page now has a "Phone sign-in & password" section: it shows whether a
  phone is signed in (and since when, never the device identifiers) and has a "Sign out driver's phone" button. New
  `GET /api/v1/drivers/{id}/device-session`. Super admin and company admin only, own company only.
- **Reset a driver's password.** New `POST /api/v1/drivers/{id}/reset-password`: the server makes a temporary password
  (`xxxx-xxxx-xxxx`, no look-alike characters) and returns it once with `Cache-Control: no-store`, or the administrator types one
  (12 to 128 characters). Every token the driver holds stops working; "also sign out the phone" frees the reservation for the
  lost-phone case. Audited as `driver.password_reset`; the password never reaches the audit trail or the logs.

#### Fixed
- **The driver app's "Change password" never worked.** The app calls `POST /api/v1/mobile/change-password`, which the server
  did not have (it only exists in the old Phase 6 notes). It does now: driver accounts only, current password required,
  throttled, the phone keeps its session. Without it a driver could not replace the temporary password an administrator
  hands out.

### Phase 5.1: lock files (reproducible builds)

#### Changed
- **Backend:** `backend/requirements.in` now holds the version ranges; `backend/requirements.txt` is generated from it
  (`pip-compile --generate-hashes`, Python 3.12) with the exact version and the SHA-256 of every file, 34 packages. The Docker
  image installs it with `pip install --require-hashes`, so a redeploy can no longer pull a newer or tampered package.
  CI installs the same file before the test-only tools, so the tests run on what ships.
- **Web:** `web/package-lock.json` is committed; `web/Dockerfile` and CI run `npm ci` (no more `npm install` fallback; the build
  fails if the lock file and `package.json` disagree).
- `backend/test_lock_files.py` (7 tests): every range is satisfied by the locked version, every pin has checksums, the lock was made
  for the image's Python, the web lock matches `package.json` and has integrity hashes, images and CI install exactly the lock files.
- Weekly `pip-audit` now audits the locked versions, i.e. what is deployed.

#### Notes
- Dependabot updates `requirements.in` and `requirements.txt` together (pip-compile support) and `package.json` with `package-lock.json`.
  Its open "update requirement" pull requests for the backend (#7, #9, #10, #12, #14) are superseded: the lock already resolves to the
  newest versions their ranges allowed.

### Phase 4.2: encrypted off-server backup copy (Google Drive)

#### Added
- `ops/backup/offsite.sh`: after every good dump, `db_backup` can copy it to Google Drive (or any folder, `NUQATI_OFFSITE=local`)
  **encrypted on the server first** (rclone `crypt`, two passphrases only the owner holds). The upload is verified against the
  checksum the destination holds for the encrypted file (`rclone cryptcheck`) before it counts; a failed copy is retried every
  hour; copies older than 30 days are deleted (the newest 3 always kept, only dump-named files touched, a failed listing deletes
  nothing). **Off by default**: nothing leaves the server until `NUQATI_OFFSITE` is set.
- Google Drive through a service account on a Shared Drive (Google Workspace) or through the owner's own OAuth client with the
  narrow `drive.file` scope (personal account). Setup guide, key custody and the data-location question for counsel:
  `docs/compliance/BACKUP_RESTORE.md` 2b and `docs/compliance/DATA_INVENTORY.md`.
- `offsite.sh test` (uploads a small file, reads it back, checks it is unreadable at the destination, deletes it),
  `offsite.sh fetch`, `offsite.sh list`, `restore_drill.sh --offsite` (restore from the off-server copy alone, with the
  passphrases from the password manager), `backup.sh offsite-retry`.
- The `db_backup` health status also turns red when the last good off-server copy is older than 50 hours or the off-server
  settings are wrong (local backups continue either way). `backup.sh once` exits 3 when the backup is good but the copy failed.
- The backup image now contains rclone (`apk add rclone`). Twelve optional settings, all empty = off/default
  (`NUQATI_OFFSITE*`, see `.env.example`).
- CI: the job "Backup and restore drill" now also runs the real rclone against a second volume: encrypted upload, verification,
  the stored file shows no plain text, restore from the off-server copy alone, wrong passphrases, a damaged copy detected and
  replaced, retention, a whole cycle, and invalid settings. 62 stand-in tests in `backend/test_ops_offsite.py`.

#### Not covered
- The Google Drive side itself (credentials, quota, token expiry) cannot be tried in CI: it needs real credentials and this
  repository is public. `offsite.sh test` does it on the server.

### Phase 4.1: request limits per user (security finding S9)

#### Added
- `backend/app/rate_limits.py`: in-memory token buckets per user for GPS samples, safety events, tracking heartbeats,
  exports and report screens (nine routes). `NUQATI_RATE_LIMIT_INGEST` (default `log`: only logs what it would refuse)
  and `NUQATI_RATE_LIMIT_REPORTS` (default `enforce`); `off` / `log` / `enforce`. See `docs/OPERATIONS.md` section 7.
- CI job **Load test (GPS ingestion)** (`ops/loadtest/`): the real API container and PostgreSQL with 50, 100, 200 and 400 simulated
  phones, a 20-phone backlog replay (2,000 samples), an abusive client next to 50 normal phones, and exports during ingestion.
  It fails on errors, refused normal phones, lost samples or tracebacks; speed is reported in the job summary, not judged.
- `backend/app/db_pool.py`: the database connection pool is now explicit (`NUQATI_DB_POOL_SIZE` 5, `NUQATI_DB_MAX_OVERFLOW` 10, the
  same numbers as before) and a request is admitted only when a slot is free (`NUQATI_DB_REQUEST_SLOTS`, default 10). See
  `docs/OPERATIONS.md` section 8.
- A refused request answers HTTP 429 with `Retry-After`. The driver app keeps the data and retries; the text never contains the one
  phrase the app uses to drop a GPS point, and a test reads `driver_app/main.dart` to keep it that way.

#### Fixed
- **The API stalled when many requests arrived at once.** The load test (300 phones sending at the same instant, and 400 phones
  at 200 requests per second) made every worker thread wait for a database connection that another waiting request held; the API
  did nothing for 30 seconds, answered the waiting requests with HTTP 500 (`QueuePool limit of size 5 overflow 10 reached`) and
  repeated. It could happen in production when all phones upload their backlog after an API restart. `get_db` is now asynchronous
  and admits only as many requests as the pool can serve (10 of 15 connections; the rest are kept for the readiness check and
  routes that open their own connection), the others wait in the event loop without holding a thread. Phones kept their data
  during the stalls (the app retries), so nothing was lost, but the API was unusable. Measured in CI with 300 phones sending at
  once: before, 600 of 900 requests failed; with the limit switched off in a control run, 731 of 900 failed (107 pool errors);
  after, 0 of 900 failed (p95 1.6 s). 400 phones (140 to 170 requests per second) now complete with a median answer of 2 to 3 s instead
  of failing.

### Phase 4.3: two-step sign-in for dashboard accounts (security finding S4c)

#### Added
- **Two-step sign-in with an authenticator app (TOTP, RFC 6238), optional.** Off until `NUQATI_MFA_KEY` is set; nothing changes for anyone before
  that. Then any dashboard account can switch it on under **My account**; `NUQATI_MFA_REQUIRED_ROLES` (for example `super_admin,company_admin`)
  makes it compulsory: a person in such a role who has not set it up is taken to the setup right after the password and gets a session only when it is done.
- `POST /api/v1/auth/login` answers `mfa_required` (or `mfa_setup_required`) without an access token for such accounts; `POST /api/v1/auth/login/mfa`
  completes the sign-in with a 6-digit code or a recovery code. New routes under `/api/v1/auth/mfa` (status, enroll, confirm, recovery codes, disable) and
  `/api/v1/users/{id}/mfa` (status, reset; super admin). Server command `python -m app.mfa_tools [status|reset] EMAIL` for the case that nobody can reset an account.
- Web: second step on the sign-in screen, forced setup screen for required roles, **Two-step sign-in** panel under My account, reset button on the user page.
  Manager app: asks for the code (setup is done once in the web dashboard).
- Migration `0002`: tables `user_mfa` and `user_mfa_recovery_codes` (the first real revision; additive; removed with the account).
- Dependency: `cryptography` (AES-256-GCM for the stored authenticator secrets).
- Safety: a code works once; 5 wrong codes lock the second step for 15 minutes, then longer (up to 24 hours); the secret is stored encrypted under its own
  key (not the token-signing secret, so an emergency rotation of that does not lock anyone out); an enrolled account is never let in with the password
  alone, not even when the key is lost (it fails closed and the runbook says how to recover); recovery codes are stored as salted hashes; every step is
  in the security audit trail (`auth.login` outcome `pending`, `auth.mfa`, `auth.mfa_enroll`, `auth.mfa_recovery`, `auth.mfa_disable`, `auth.mfa_reset`).
- Tests: `test_mfa_units.py` (RFC 6238 vectors and more, 36 cases), `test_mfa_postgres.py` (14 end-to-end cases); the CI job **Migrations** now proves that a
  pre-Alembic database is adopted and upgraded to `0002` in one start, adding only `0002`'s objects and ending identical to a new database.
- Runbook: `docs/OPERATIONS.md` section 9 (rollout order, lost phone, last super admin, key loss and rotation); `SECRET_ROTATION.md`, `BACKUP_RESTORE.md`
  (the key must be saved with the other secrets), `DATA_INVENTORY.md`, `RETENTION_SCHEDULE.md` R16.

#### Changed
- The Migrations job and `test_migrations.py` expect head revision `0002`; the CI probe revisions are now `0003`.
- The guard tests list the new public route (`/api/v1/auth/login/mfa`, throttled) and three audit helpers that are not routes.

#### Not included
- No QR code (the setup screen shows the key to type and an `otpauth://` link that opens the authenticator app on the same phone); no push or SMS codes;
  drivers are not covered (they sign in with their own flow and a bound device).

### Phase 5.2: no third-party script in the map frames (security finding S5)

#### Changed
- The two map frames (`FleetPositionMap.tsx`, `TripLiveMap.tsx`) no longer load Leaflet from `unpkg.com`. Leaflet 1.9.4 (same version) comes
  from the locked npm package and is written into each frame (`web/src/leafletInline.ts`). A compromised or unreachable CDN can no longer
  read fleet positions or blank the maps, and unpkg no longer sees dashboard users' addresses.
- Content-Security-Policy (`web/Caddyfile`): `unpkg.com` removed from `script-src` and `style-src`; `connect-src` narrowed from
  `'self' https: wss:` to `'self'` (every request the dashboard makes goes to its own origin; map tiles are images).
- The frame HTML is now built by two exported functions (`buildFleetMapHtml`, `buildTripMapHtml`); the markup and script are unchanged.

#### Added
- CI step "Map frames render in a real browser with no network" (`web/scripts/check-map-frames.mjs`): builds both frames with the real
  code, opens them in headless Chrome with every host name unresolvable, counts the drawn vehicles, events and geofences, and runs a
  control without the Leaflet script that must fail the same checks.
- `backend/test_web_csp.py`: the policy allows no script host and `connect-src 'self'`; no `unpkg.com` anywhere in `web/`.

#### Not verified
- How the maps look in the production dashboard (CI renders both frames in Chrome and counts shapes, it does not compare pixels).

### Phase 3.4: the application no longer creates tables itself

#### Changed
- **Alembic is now the only way the schema changes.** The 38 SQL statements and 5 `create_all` calls that ran while the
  application modules were imported (16 modules) are removed. Tables, columns and indexes come from the Alembic
  baseline (`0001`) and later revisions. A test fails if application code contains `CREATE TABLE`, `ALTER TABLE`,
  `CREATE INDEX` or `create_all`.
- **Migrations run by default.** The `api` container applies pending migrations before it starts
  (`NUQATI_RUN_MIGRATIONS` now defaults to `1`; `0` skips it). `python -m app.bootstrap_admin` no longer creates tables;
  it asks you to run `python -m app.migrate` first.
- The integration tests (`test_auth_runtime_postgres.py`, `test_security_audit_postgres.py`) and the CI jobs for backups and
  workers build their database with `python -m app.migrate`.
- CI job **Migrations**: a database built only by migrations; importing the whole application changes nothing in the schema;
  every table and column of the ORM models exists in the migrated schema (`ops/ci/check_models.py`); an existing database
  (the baseline applied without `alembic_version`) is adopted unchanged; incomplete databases are refused; failing and
  good revisions; the container with migrations on by default, failing fast, and switched off (then no table is created).
- A test pins the SHA-256 of `0001_baseline.sql`: a released revision is never edited.

#### Removed
- The one-off backfill of `mobile_trip_numbers` (it ran only while that table was empty, which production has long
  passed; trips get their number when first needed). The temporary baseline tools `ops/ci/schema_dump.sh` and
  `baseline_rewrite.sed`.

#### Upgrade note
- Before merging, set `NUQATI_RUN_MIGRATIONS=1` on the Phase 3.3 deployment and check for `Existing database adopted`
  in the `api` log (`docs/DEPLOY_COOLIFY.md`). A database too old for the baseline can be brought up to date once with commit
  `56c09fe`, the last version that still creates missing tables itself.

### Phase 3.3: database migrations (Alembic)

#### Added
- **Alembic migrations, off by default.** `backend/app/migrations/` (revision `0001` = the schema the application built
  by itself until Phase 3.2, `versions/0001_baseline.sql`) and `python -m app.migrate` (`upgrade`, `status`, `check`,
  `new`). An existing database is adopted: compared with the baseline in a scratch schema that is rolled back and
  then only marked as revision `0001`, nothing changed; a database that lacks tables or columns is refused with a list.
  One run at a time (advisory lock). A failing revision is rolled back completely.
- `NUQATI_RUN_MIGRATIONS` (default `0`): when `1` the `api` container migrates before it starts and stops if that fails.
  With `0` it starts exactly as before.
- CI job **Migrations** on a real PostgreSQL: the committed baseline equals what the application's own code builds; a
  database built only by migrations has an identical schema (columns, defaults, constraints, indexes, sequences) and the
  old start-up SQL changes nothing on it; adoption changes nothing; missing table/column is refused and left alone; a
  failing revision leaves no trace and a good one applies; the container starts with migrations on, fails fast on a bad
  database, and is unchanged with them off.
- `backend/test_migrations.py` (23 tests) including a guard that **freezes the old start-up SQL**: a new
  `CREATE TABLE`, `ALTER TABLE`, `CREATE INDEX` or `create_all` in application code fails the build with
  "add an Alembic revision instead".

#### Changed
- `docs/DEVELOPMENT.md` section 6 (how to make a schema change), `docs/DEPLOY_COOLIFY.md` (turning migrations on),
  `docs/OPERATIONS.md` (symptoms), `docs/ARCHITECTURE.md`.
- `backend/requirements.txt`: `alembic>=1.13,<2`.

### Phase 3.2: worker health checks

#### Added
- **Heartbeat for the background workers.** `backend/app/heartbeat.py` (standard library only). The tracker receiver
  beats every 15 s from its event loop, the report scheduler once per cycle. `compose.yml` gives both services a
  healthcheck (`python -m app.heartbeat <name> <limit>`; limits 90 s and 15 min), so a frozen receiver or a stuck
  scheduler shows as unhealthy in Coolify instead of "running". The optional second-source file
  `hardware-teltonika.compose.yml` gets the same check.
- **Optional watchdog, off by default.** `NUQATI_WORKER_WATCHDOG_SECONDS` (minimum 120): a thread in each worker ends
  the process with exit code 70 when its heartbeat is that old, so `restart: unless-stopped` starts a fresh one.
- CI job **Worker health checks**: the real receiver and scheduler run in containers against PostgreSQL; both report
  healthy, a receiver frozen with SIGSTOP turns unhealthy and recovers after SIGCONT. `backend/test_worker_heartbeat.py`
  adds 37 tests (module, a real process exiting with code 70, and the wiring between `compose.yml` and the workers).

#### Changed
- `docs/OPERATIONS.md`: what the worker checks show and do not show, the watchdog, updated symptom table.

### Phase 3.1: reliability and operations

#### Added
- **Daily database backup.** New `db_backup` service in `compose.yml` (code in `ops/backup/`). It writes one
  `pg_dump` custom-format dump a day (23:00 UTC) into the new volume `nuqati_backups`, reads each dump back with
  `pg_restore --list` before accepting it, writes under a temporary name so a half-written file is never taken for a
  backup, keeps 14 days (never fewer than 3 dumps) and logs a warning when a dump is less than half the size of the
  previous one. Its healthcheck turns red when the last good dump is older than 26 hours. Settings:
  `NUQATI_BACKUP_HOUR_UTC`, `NUQATI_BACKUP_KEEP_DAYS`. The dumps are on the same server; the off-server copy
  stays manual.
- **Restore drill in one command.** `docker exec <db_backup-container> /usr/local/bin/restore_drill.sh` restores the
  newest dump into a throw-away database, compares the main tables with the live database (read-only), prints a
  `RESULT:` line for the drill log and always drops the copy again.
- `docs/OPERATIONS.md`: services and what is monitored, external uptime monitoring on `/api/v1/ready`, weekly checks,
  disk growth, a symptom table and what is not covered yet.
- CI job **Backup and restore drill**: real PostgreSQL with the application's real schema, the backup image built
  through `compose.yml`, a backup, the health signal, a restore drill, and the failure cases (wrong password,
  empty volume). `backend/test_ops_backup_scripts.py` adds 33 fast logic tests with stand-in PostgreSQL programs.

#### Changed
- **Container logs are capped** at 5 files of 10 MB per service (`x-logging` in `compose.yml`). Docker's default has no
  limit and can fill the disk.
- **Database connections** give up after 5 seconds (`connect_timeout`, PostgreSQL only), so `/api/v1/ready` answers
  `503` quickly when the database does not respond instead of waiting for the operating system's default.
- Compliance documents: `BACKUP_RESTORE.md` (automatic on-server dumps, one-command drill), `RETENTION_SCHEDULE.md`
  (R15: 14 days on the server, 30 days off the server), `DATA_INVENTORY.md` (backups row).

#### After merging
The first deployment builds one more image and creates the `nuqati_backups` volume; the first dump is taken a few
minutes after `db_backup` starts. Run the first restore drill and record it in `BACKUP_RESTORE.md` section 6.

### Phase 2.1: security audit trail, hardening and compliance documents

#### Added
- **Security audit trail.** New table `security_audit` (created at API start, like the other tables) and the helper
  `backend/app/audit.py`. One row per event: sign-in successes and failures (dashboard and driver), logout, password
  reset and e-mail-change steps, password change, user / driver / vehicle / company create, edit, deactivate and
  delete, odometer correction, driver device release, invitations, live-share links, threshold, event-policy,
  geofence and branding changes, report exports, and scheduled-report changes. It stores the actor, company,
  target, outcome and the client IP of authentication events; passwords, tokens and coordinates are filtered out;
  a failed sign-in for an unknown account stores no identifier. The handlers' behaviour is unchanged (checked: removing
  the audit calls restores the original code, statement for statement).
- `GET /api/v1/security-audit` (new module `features/security_audit_log.py`): newest first, filters `company_id`,
  `action`, `actor_user_id`, `outcome`, `since`, paging. Super admin: all companies. Company admin: own company only.
- `POST /api/v1/auth/logout`: ends every session of the signed-in dashboard user (raises `auth_version`). The web
  **Log out** button calls it after clearing its own session.
- **Secret rotation window.** `NUQATI_AUTH_SECRET_PREVIOUS` is accepted for verifying tokens only, never for
  signing; remove it after 30 days. Without it, behaviour is unchanged. `compose.yml` passes the variable through.
- `.github/workflows/security.yml`: advisory weekly checks (pip-audit, npm audit, CodeQL for Python and
  JavaScript/TypeScript, gitleaks). Every job is `continue-on-error`; nothing blocks a merge or deploy. It also
  attaches `backend-requirements.lock.txt` (today's resolved backend versions) as an artifact.
- Tests: `backend/test_security_guards.py` (the exact list of 15 routes that need no login, SQL text only assembled
  in reviewed places, no unsafe calls, audit calls present and free of secrets, docs off in production),
  `backend/test_security_units.py` (audit helper, rotation window) and `backend/test_security_audit_postgres.py`
  (audit rows, logout, scoping, rotation end to end, docs off; runs in CI against PostgreSQL).
- `docs/compliance/`: data inventory, **proposed** retention schedule, incident-response runbook (72-hour
  notification step), data-subject request procedure (30-day answer), backup and restore runbook, secret-rotation
  runbook. They are operating documents, not legal advice.

#### Changed
- The interactive API docs (`/docs`, `/redoc`, `/openapi.json`) are off unless `NUQATI_ENABLE_API_DOCS=1`. The local
  `docker-compose.yml` sets it; the production `compose.yml` does not. Through the public site they were never
  reachable (Caddy proxies only `/api/*`); this closes the direct container port as well.
- The web app removes `?invite=`, `?reset=` and `?confirm_email=` from the address bar right after reading the
  token, so it stays out of browser history and screenshots. `?live_share=` is untouched.
- Android: `android:allowBackup="false"` is now added by the manifest patch in `build-android.yml`,
  `build-driver-release.yml`, `build-manager-android.yml` and `build-manager-release-fixed-version.yml` (applies to the
  next app builds).
- `ci.yml` and `make test-pg` also run `test_security_audit_postgres.py`.

### Phase 1.1: backend `main.py` split into modules (no application behaviour changed)

#### Changed
- `backend/app/main.py` (about 4,000 lines) is now a 56-line assembly file. Its code moved, statement
  for statement (only ten relative imports inside functions had to change, see Fixed), into `backend/app/api_app.py` (app object, CORS, base schema)
  and 20 modules in `backend/app/features/`. The import order in `main.py` is the route-registration
  and import-time-SQL order of the old file, so all routes keep their precedence. Module map:
  `docs/ARCHITECTURE.md`, section 1a.
- Tests that read code text from `main.py` (`test_company_one_page_editor.py`,
  `test_handover_integration_contract.py`, `test_driver_vpn_queue_contract.py`,
  `test_native_tracking_regression_contract.py`, `test_safety_counts_trip_number_contract.py`) now
  read it through the new `backend/backend_source.py`.

#### Fixed
- Ten relative imports inside functions (`from .vehicle_handover import ...` x9 and `from .db import
  SessionLocal` in the startup hook `initialize_legacy_tyre_schedules`) pointed at `app.features.*` after the
  move and would have failed at startup / on driver, vehicle and company edits. They now use `..`.

#### Added
- `backend/test_repo_hygiene.py`: every relative import (also inside functions) must resolve to a real module and name;
  the modules Docker/compose start must exist; no application code in `backend/` root; `main.py` may only assemble; every feature module that has routes
  must be imported by `main.py`; feature modules must not import `main.py`.
- CI Docker check also asserts that `api_app.py` and the `features/` modules are in the API image.

### Phase 0: repository hygiene and safety net (no application behaviour changed)

#### Added
- `README.md` with architecture diagram, layout and quick start; `docs/ARCHITECTURE.md`,
  `docs/DEVELOPMENT.md`, `CONTRIBUTING.md`, `.env.example`, pull-request template.
- CI: `.github/workflows/ci.yml` (backend tests on SQLite and PostgreSQL, web type-check and
  build, Docker image / compose / Caddyfile checks, advisory Ruff lint) and
  `ci-flutter.yml` (`flutter analyze` for both apps on pull requests).
- `backend/requirements-test.txt` (referenced by the 2026-11-12 security notes but missing).
- `backend/test_repo_hygiene.py`: repository-layout guards.
- `.github/dependabot.yml`, `pyproject.toml` (pytest and Ruff settings), `Makefile`.
- `.gitignore`, `.editorconfig`, `.gitattributes`.

#### Changed
- `mobile/` is now `driver_app/` and `manager/` is now `manager_app/`; workflows and contract
  tests updated. **Existing habits that upload into `mobile/` or `manager/` must change.**
- `download` renamed to `.dockerignore`, so the Coolify build context really is the minimal one
  described in `docs/history/COOLIFY_DOCKER_CONTEXT_FIX_2026-11-14.md`. This is the only change
  that affects a deployed build; revert that single commit if the Coolify build misbehaves.
- The 34 patch notes and audits moved from the repository root to `docs/history/` (unchanged),
  and `DEPLOY_COOLIFY.md` moved to `docs/`.
- Driver README rewritten to describe the real file layout.

#### Removed
- Committed bytecode `backend/app/__pycache__/main.cpython-313.pyc`.
- Root `GeofenceMapPicker.tsx` (byte-identical to `web/src/GeofenceMapPicker.tsx`).
- Two empty placeholder files (`manager/assets/1`, `mobile/android_camera_activity/1`).

#### Known limits
- The new workflows were validated statically only and have not run on GitHub yet.
- Flutter builds still generate their platform projects in CI; no `flutter test` suite exists.
- `web/package-lock.json` is still not committed (CI uploads a generated one).
