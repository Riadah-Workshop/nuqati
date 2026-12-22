# Nuqati on iOS (driver and manager apps)

This is the working note for putting the two Flutter apps on iPhones. It says what exists, what CI proves, what only a real iPhone
can prove, and exactly what you have to do on the Apple side. Last updated with Phase 5.9 (see `CHANGELOG.md`).

## 1. Where things stand

| Part | State |
|---|---|
| Both apps build for iOS | Yes. `ci-ios.yml` builds the driver and the manager for the iOS simulator on every pull request that touches them. |
| Both apps **start** on iOS | Yes, proven by the same job: it boots an iPhone simulator, starts each app and checks that it reaches its sign-in screen. |
| Driver: tracking channel and plugins | Proven on the simulator: the native recorder answers on its channel, secure storage works, the permission plugin has location permissions compiled in. |
| Driver: tracking itself (GPS in the background, screen locked) | **Written, never run on an iPhone.** A simulator cannot test it. See section 5. |
| Signed build to TestFlight | Works: `release-ios.yml` has built and uploaded a driver build (the first run stopped at signing because the key secret had lost its line breaks; `ops/ios/store_api_key.py` now repairs that). Needs your Apple account (section 2). |
| App icon | A 1024 x 1024 opaque icon redrawn from the existing mark (`assets/nuqati_icon_ios.png`). Replace it with a designer's artwork when you have one. |
| App Store listing | Driver: texts in `ops/ios/store_listing/driver/`, sent by the workflow *App Store listing (check, fill in)*; public listing chosen on 22 December 2026 (section 6, `docs/STORE-LISTING.md` section 8). Not submitted yet. Manager: not started. |

Bundle identifiers: `sa.alriadah.nuqati.driver` and `sa.alriadah.nuqati.manager`. Names shown on the phone: *Nuqati Driver*, *Nuqati Manager*.
Override with the GitHub variables `IOS_DRIVER_BUNDLE_ID` / `IOS_MANAGER_BUNDLE_ID` **before the first upload** (a bundle id cannot change afterwards).

## 2. What you have to do on the Apple side (once)

Nothing here can be done by me: it needs your Apple account.

1. **Join the Apple Developer Program** (developer.apple.com/programs/enroll). For a company, choose *Organization*: Apple asks for a
   D-U-N-S number and checks that you can act for the company, which can take days to weeks. An *Individual* account is quick but the
   apps then carry a person's name as the seller. Do this first; everything else waits for it.
2. **Create the app records.** App Store Connect > Apps > **+** > New App: platform iOS; name *Nuqati Driver* (App Store names are
   unique worldwide: if taken, add a word, e.g. *Nuqati Fleet Driver*; this is the store name, the icon label stays *Nuqati Driver*);
   primary language; the bundle id from the list (it appears there after step 3's first run, or register it first under
   developer.apple.com > Certificates, Identifiers & Profiles > Identifiers > **+** > App IDs > App); SKU = any text, e.g. `nuqati-driver`.
   Repeat for the manager.
3. **Create an API key** for GitHub: App Store Connect > Users and Access > Integrations > App Store Connect API > Team Keys > **+**.
   Name: *GitHub Actions*. Access: **Admin** (Xcode needs it to create the signing certificate and profile for you). Download the
   `AuthKey_XXXX.p8` file **now** (Apple shows it once) and note the **Key ID** (shown in the table) and the **Issuer ID** (shown above it).
4. **Find your Team ID:** developer.apple.com > Membership details > Team ID (10 characters).
4b. **Register one iPhone** (needed once the app has push notifications). The Push Notifications capability makes Xcode create a development
   profile for the app when it archives, and Apple refuses to make one for a team that has no registered device: the run stops at *Archive and
   sign* with *"Your team has no devices from which to generate a provisioning profile"* (the log then says what to do). Register your own
   iPhone, once: developer.apple.com > Certificates, Identifiers & Profiles > **Devices** > **+** > platform *iOS*, any name (for example
   *My iPhone*), and the phone's **UDID**. To read the UDID on Windows: install *Apple Devices* from the Microsoft Store (or iTunes), connect the
   iPhone with its cable, select it, and click the line with the serial number until it shows the **UDID**; right-click it to copy (wording differs
   a little between versions). On a Mac: Finder > the iPhone > click the line under its name until the UDID shows. The UDID is not a secret, but
   it is not needed anywhere else. A registered device counts toward Apple's limit of 100 iPhones per year; one is plenty.
5. **Give GitHub the four values:** repository > Settings > Secrets and variables > Actions > New repository secret:

   | Secret | Value |
   |---|---|
   | `APPLE_TEAM_ID` | the Team ID |
   | `APPSTORE_KEY_ID` | the Key ID |
   | `APPSTORE_ISSUER_ID` | the Issuer ID |
   | `APPSTORE_API_KEY_P8` | the whole text of the `.p8` file, including the BEGIN/END lines |

   The manager release also uses `MAPTILER_API_KEY`, which already exists for the Android manager release.
   For `APPSTORE_API_KEY_P8`: open the `.p8` file in a text editor (Notepad is fine), select everything, copy, and paste it into the secret.
   The workflow repairs a key that arrived changed (Windows line endings, lines run together, the first or last line missing, quotes, or the
   whole file base64-encoded) and checks it before Xcode starts (`ops/ios/store_api_key.py`). If it still cannot be used, the run stops at the step
   *Store the App Store Connect API key for Xcode* with a sentence that says what to do (for example: an ID was pasted instead of the file, or
   the key is cut short). It never prints the key. Spaces or line breaks stuck to the Team ID, Key ID or Issuer ID are removed as well.
   The `.p8` key is a secret. The repository is public: never paste it anywhere else, and revoke it in App Store Connect if it leaks.

## 3. Releasing to TestFlight

Actions > **Release Nuqati iOS to TestFlight** > Run workflow: choose the app and the version (e.g. `1.0.0`). The build number is the run number,
so each upload is higher than the last (Apple rejects a repeat). The workflow builds, signs (automatically, through the API key) and uploads
straight to App Store Connect. Nothing is stored in this public repository. If a secret is missing it stops at the first step and names it.

Every run is a new Mac, so Xcode makes a new signing certificate each time ("Created via API"); its private key leaves with the runner.
Before signing, the workflow revokes the old ones (`ops/ios/revoke_ci_certificates.py`: only "Created via API", only older than two hours,
never a certificate a person made in Xcode). Without this the account fills up after about a dozen runs and signing fails with *"Your
account has reached the maximum number of certificates"* (run 18, 6 December 2026). If the clean-up cannot reach Apple, revoke the old
"Created via API" certificates by hand at developer.apple.com > Certificates, Identifiers & Profiles > Certificates.

Apple then processes the build (usually 5 to 30 minutes) and it appears under App Store Connect > your app > **TestFlight**.

* **Internal testers** (people with a role in your App Store Connect team, up to 100): add them to a group; no Apple review. They install
  the *TestFlight* app on the iPhone and accept the invitation. Use this for the pilot.
* **External testers** (anyone, by email or link): the first build of each version goes through Apple's *Beta App Review*.
* TestFlight builds expire after 90 days; upload a new one before that.

For a build you can only test in Xcode on a Mac, *Build Nuqati iOS (simulator and unsigned device)* produces the simulator app and an unsigned
device app (a draft release; not installable by itself).

## 4. What CI checks on every change (`ci-ios.yml`)

On a macOS runner, for the driver and the manager: generate the Xcode project, apply `ops/ios/prepare_ios_project.py`, build for the
simulator, start the app on an iPhone simulator and run `integration_test/ios_smoke_test.dart`. The driver's test checks that plugins are
registered, that the native CoreLocation recorder answers on `nuqati/native_tracking`, that the `permission_handler` location permission is
compiled in, and that the sign-in screen appears. A compile alone proved little here: the first version of this project compiled and would
have started, but its app delegate never installed the tracking channel (Flutter 3.41+ starts iOS apps differently).

A cold macOS job takes about 8 to 12 minutes per app. The simulator on a shared GitHub runner sometimes stalls (seen once: the job printed nothing for 20 minutes after the build); the step is limited to 20 minutes and prints the tail of a verbose log, so re-run the failed job. A job that fails with a test message is a real failure.

`prepare_ios_project.py` refuses a generated project it does not understand, so a future Flutter template change fails the build with a message
instead of shipping an app that starts but does not track.

## 5. What only a real iPhone can prove (do this on the first TestFlight build)

Use one iPhone, a driver account, and a short drive. Keep the phone's *Settings > Nuqati* open to compare.

1. First launch: the location questions appear; choose *Allow While Using*, then when asked choose **Change to Always Allow**. Notifications: Allow.
2. Settings > Nuqati: Location = **Always**, Precise Location = On, Background App Refresh = On. (*Check tracking permissions* in the app shows the same.)
3. Start driving with the screen **locked** for 10 minutes. A blue bar / pill shows that Nuqati uses location in the background.
4. Open the app afterwards: the trip is there with a track and points; in the web dashboard the trip appears with its points.
5. Force-quit the app (swipe it away) and drive again: whether **iOS starts a swiped-away app** for a trip depends on the iOS version (item 19 is the
   check). Apple's documentation says location monitoring does; developers report that iOS 26 does not. Where it does not, tracking resumes only
   when the driver opens the app. This is an iOS rule, not a bug: drivers must be told not to swipe the app away.
6. Handover: take the 8 photos (camera permission appears the first time).
7. Arabic and Urdu: text is right-to-left and the score ring, tiles and buttons fit (the layout fixes in Phase 5.8 apply to iOS too).
8. App Diagnostics (bug icon): send it after the drive; the `GPS_NATIVE_*` / `TRIP_NATIVE_*` lines show what the phone recorded (`docs/OPERATIONS.md` section 11).
9. **Home screen (iPhone):** after sign-in the home screen shows a slim handle ("Messages · My vehicle · My awards", with the number of unread messages) and nothing else of those three. Pull the list down from its top: the Messages, My awards, My Vehicle and Periodic maintenance buttons appear; swipe up: they hide. A tap on the handle does the same. Choosing a button hides the panel again when you come back.
10. **Low Power Mode:** switch it on (Control Centre or Settings > Battery). Within about 8 seconds an orange banner appears on every screen and, if no trip is running, a prompt that cannot be closed by touching outside it. *Open Settings* opens the Nuqati page of Settings (iOS offers no way to open the Battery page). Switch it off: the banner goes away. With the app in the background during a trip, switch Low Power Mode on: a notification "Low Power Mode is on..." arrives from the recorder.
11. **Workshop request:** *Request workshop help* > describe > *Send request*: no question about the location; the confirmation says "your location was sent" (or "no location" if Location is off for Nuqati). In the web dashboard the request shows the position.
12. **Screen sizes:** if you have more than one iPhone (or Settings > Display & Brightness > Display Zoom > Larger Text), open the app on each: nothing is cut off at the sides or under the notch / Dynamic Island, also with the phone held sideways.
13. **Notifications with the app closed:** first the one-time server setup in `docs/OPERATIONS.md` section 14 (an Apple push key and three settings, then redeploy). On the phone: sign in and allow notifications when iOS asks (there is no test button in the app any more). Close the app completely (swipe it away) and send a message from the dashboard to that driver: a notification "You have a new message from your company" appears (in the language chosen in the app) and opening the app shows the message. Sign out and send another message: nothing arrives on that phone. If nothing arrives, the `api` log lines starting with `push:` say whether the server is not set up or Apple refused, and what to fix.
14. **Screen locked (needs the build with the keychain change):** sign in, check the home screen shows the vehicle, press the side button to lock the phone and drive (or ride) for five minutes at 20 km/h or more, with the phone locked the whole time. On the dashboard, *Driver connectivity* must show the driver *Connected* with a "last seen" within a minute during the drive, and the live map must move; the GPS points must not pile up in *Queued GPS*. Then unlock and open *Maintenance > App Diagnostics*: there must be `IOS_TRIP_LIVE distance_m=...` lines once a minute with the times of the drive (distance growing), and no `SYNC_BLOCKED_NO_VERIFIED_OWNER` in those minutes. The first start of the new build also writes `KEYCHAIN_MOVE entries=N failed=0` once; if the phone asks you to sign in again after updating, that is the move failing on one entry (`KEYCHAIN_MOVE_FAILED key=...` names it): sign in once and the problem is gone. If a locked-screen drive still does not upload, send the `GPS_`, `SYNC_` and `IOS_TRIP_LIVE` lines from that time.
15. **Screen fit (needs the build with the flexible layout):** on each iPhone you have (a small one, a large one) and, in *Settings > Display & Brightness > Text Size*, at the default and at a larger size: start a trip and look at the *My points* screen without scrolling. The driver card (name, company, plate, model, odometer with a "≈"), the trip row ("Trip #N · Live"), the ring and the five counters should be fully visible above the bottom bar on a normal-size iPhone; on a small one a little scrolling is acceptable but nothing may be cut off or overlap. Send a screenshot of any screen where something is cut, overlaps, or is too small to read.
16. **A trip ends by itself, also indoors:** drive (or ride) for a few minutes, park, and walk inside a building with the phone (do not open the app). Within about five minutes the trip must be closed: open the app, the *My points* screen shows the finished trip, not a countdown stuck at "Ends in 0 s", and the dashboard shows the trip as ended. While it is counting down the card shows "Ends in N s". A tunnel or a basement car park of more than four minutes without a usable GPS signal also closes the trip; driving on starts a new one after about five seconds of steady movement.
17. **The GPS sign:** on the home screen the sign at the top right of the driver card is **green** when the phone has a usable fix right now (the position is accurate to 30 m or better, the speed is known, and it was updated in the last 15 seconds) and **orange** otherwise (indoors, no signal yet, Location Services off, Nuqati not set to *Always*, or Privacy Mode on). Tap the sign: the app says in words which it is and what is missing. Outdoors with a clear sky it must turn green within about half a minute of opening the app.
18. **Driving warnings:** on a safe road, drive above the company's speed limit (100 km/h unless your company set another) for a few seconds, and brake or accelerate hard (more than 3 m/s², about 11 km/h in one second): a notification "Speeding detected", "Harsh braking" or "Harsh acceleration" appears with the app open (as a banner while you are in the app), with the app in the background and with the screen locked. With the app open every warning shows, also when a cornering warning follows a braking warning a second later. It does **not** appear if the app was force-quit (swiped away): iOS does not run it then. Cornering needs far less than the other three (an ordinary turn at 40 km/h is enough, 3.5 m/s² sideways), so **only cornering warnings on a normal drive is expected**: a braking or acceleration warning needs a real hard stop or start, and speeding needs the limit. To see whether a drive got there, open *Maintenance > App Diagnostics* and read the `IOS_TRIP_LIVE` lines: `limit_kmh=100 peak_kmh=87 brake_limit=3 peak_brake=1.8 accel_limit=3 peak_accel=1.2 policy=true` means the drive reached 87 km/h, braked at most 1.8 m/s² and accelerated at most 1.2 m/s²: below the limits, so no warning is right. `policy=false` means the company's values never reached the phone (the defaults are used). They also end with `notifications=allowed` (or `denied`, `not_asked`) and `last_alert_error=`; `denied` means turning *Notifications > Allow Notifications* on for Nuqati in iPhone Settings. To test without a hard stop: in the dashboard lower the company's values (*Settings*, driving thresholds: speeding limit down to 20 km/h, harsh braking and harsh acceleration down to 1 m/s²), wait a minute (the phone checks the policy every minute), and drive normally; set them back afterwards.
19. **A closed app starts the trip by itself:** needs *Location = Always* (item 2). Park, open the app, and wait two minutes; *Maintenance > App Diagnostics* shows an `IOS_WAKE_STATE` line with `location=always fence=set`. Then (a) lock the phone, leave it in your pocket, and drive off: the trip starts by itself and you get the notification "Nuqati started recording your trip." only when iOS had ended the app; (b) swipe the app away, wait five minutes, drive about 1 km: if iOS starts the app the notification arrives a short way down the road, and after opening the app the diagnostics hold `IOS_WOKEN_BY_LOCATION source=region_exit` (or `relaunch`) and `wakes=` has grown. If nothing arrives in (b), your iOS does not start swiped-away apps: leave the app open in the background (do not swipe it away). What to expect when it works: the trip begins some hundred metres after the start (iOS reports leaving the 150 m fence a little late, and the trip begins after a few seconds of steady driving), and, because the app is not running to upload, the trip reaches the dashboard when the app is next opened or run by iOS. `fence=none` with a parked phone means the fence was refused (`fence_error=`, usually Location is not Always); `location=when_in_use` is the usual reason a closed app never starts.
20. **Geofence entry and exit:** in the dashboard draw a zone (circle or polygon) next to a place you can drive through, and set a speed limit on it if you want to try the advice. Wait a minute for the phone to pick it up, record a trip (start driving), and cross the edge: "Entered: <zone>" and "Exited: <zone>" appear as a notification (title "Nuqati geofence"), also with the screen locked, and as a banner while the app is open. Entering a zone faster than its own limit shows "Entering <zone>. Speed limit N km/h. Reduce your speed." instead. Nothing shows when you are neither in a recorded trip nor moving at 10 km/h or more (walking with the phone, or sitting in a parked car), and the first fix only sets the starting state: begin outside the zone, or leave it first, to see both. Leaving a yard or a gate counts even before the trip is recorded (it begins after about 10 seconds of steady movement). The phone remembers inside/outside for 10 minutes, so a crossing that happened while the app was closed is still reported when it restarts.
    **If nothing shows**, open App Diagnostics and send me these lines: `IOS_GEOFENCE_STATE zones=… inside=… checked_age_s=… skipped_accuracy=…` (once a minute: how many zones the phone holds and is inside, how long ago an accurate fix last checked them, how many fixes were too inaccurate) and `IOS_GEOFENCE_CROSSING … result=announced|not_driving|alerts_off` (one per crossing: what the recorder did with it). `zones=0` means the zone never reached the phone (assigned vehicle? 60 s check); a high `skipped_accuracy` with a large `checked_age_s` means the GPS was never accurate enough (20 m); `result=announced` with no notification means iOS did not show it (Settings > Notifications > Nuqati).

21. **The trip state returns to "Waiting for trip":** end a trip (stop for 4 minutes). The row under the driver card says "Ended" for about 10 seconds, then "Waiting for trip" by itself; the points of the trip you just finished stay on the screen below it.
22. **The countdown survives closing the app:** stop the car, wait until "Ends in N s" shows (for example 150 s left), swipe the app away, open it again after about 30 seconds: it shows about 120 s, not 240 s. If you open it after more than 4 minutes, the trip has ended and the end time is 4 minutes after you stopped, not the moment you opened the app.

23. **Settings tab:** at the top only a small handle "My vehicle" shows. Pull the list down (or press the handle): "My Vehicle · Receive / Return" and "Periodic maintenance" appear; swipe up, or open another tab and come back: hidden again. Under "Driving safety notifications" and "Camera activity safety warning" there is no paragraph; press the small "i": the explanation shows and goes away by itself after 8 seconds. "English" is on one line in the language bar (also on the sign-in screen), in every language and with the largest text size. Check the profile card in Arabic and Urdu (a long company name wraps) and on a small iPhone.

24. **A notification with the app open:** open Nuqati and keep it in front, drive until a warning is made (item 18 says how to lower the company's thresholds to get one easily), or cross a geofence. A banner with sound drops from the top of the screen *over* the app, as it does with the screen locked, and the warning card inside the app shows too. Nothing appears twice. Tap the banner: the app stays open. Turn "Driving safety notifications" off in Settings: no banner appears.
25. **Trip completed:** end a trip (stop for 4 minutes) once with the screen locked, once with the app open, once with the app in another app's way (home screen). In all three: "Nuqati - Trip completed / Your trip has ended. Open Nuqati to review your driving score." Tapping it opens Nuqati; the trip is uploaded and the score appears. With "Driving safety notifications" off there is no notice. Opening the app hours after a trip ended does not show a notice for it.
26. **The app ended during a trip:** start a trip, then swipe Nuqati away in the app switcher. Within about 3 minutes (6 if the car was stopped) iOS shows "Nuqati stopped recording your trip. Open Nuqati to keep it recording." Open the app: the notice goes away and the trip carries on. As a control, lock the screen and leave the app in the switcher for 10 minutes while driving: no such notice must appear (it is moved forward every 30 seconds while the recorder runs); if it does, send the `IOS_TRIP_LIVE` lines (`presenter=`, `stopped_notice=`).

27. **Starting by itself after a swipe and after a restart:** (a) with no trip, swipe Nuqati away, do not open it, and drive at least 2 km. Then open the app and look at App Diagnostics: `IOS_WOKEN_BY_LOCATION source=...` with a time during the drive means iOS started it (the trip is in the list, minus its first few hundred metres); no such line means this iOS version does not start a swiped-away app, and only the notice of item 26 remains. (b) Restart the phone, unlock it once, do not open Nuqati, and drive: the same lines tell. (c) In both cases send the `IOS_WAKE_STATE` line (`bg_session=`, `service_session=`, `live_update_age_s=`, `last_wake=`). Location access must be *Always* and Low Power Mode off.

Send me the diagnostics and screenshots of anything odd. iOS background behaviour differs by model and iOS version, so expect a round or two of fixes.

## 6. App Store review and distribution (when you go beyond TestFlight)

* **The listing texts, privacy label answers, review notes and the steps in App Store Connect** are drafted in `docs/STORE-LISTING.md`.
* **Decided for Nuqati Driver (22 December 2026): a public App Store listing.** Anyone can find and install it; only people with an
  account from their company can sign in. If App Review asks for private distribution instead (guideline 3.2), request Unlisted
  App Distribution for the app. The steps are in `docs/STORE-LISTING.md` section 8.
* **Distribution choices**: a normal public App Store listing; *Unlisted App Distribution* (only people with the link); *Custom Apps* through
  Apple Business Manager (private to named organizations); or TestFlight only. A fleet app for your own customers' drivers usually fits
  *unlisted* or *custom*; decide before filling the listing.
* **Nuqati is for client companies' staff only.** There is no sign-up in the driver or manager app: a Super Admin invites each company's
  administrators and they add their drivers and staff (the dashboard and the API have no way for a stranger to make an account). So use
  **Unlisted App Distribution** (request it from Apple for the app; the link is then shared only with client companies) or **Custom Apps**
  (in App Store Connect, *Pricing and Availability*, choose private distribution and enter each client company's Apple Business Manager
  Organization ID; the company gets the app in its own Apple Business Manager and hands it to its people through device management or
  redemption codes). A Custom App cannot later be made public, so decide before the first submission. The Android counterpart (a
  private app in Managed Google Play) is in `docs/OPERATIONS.md` section 20.
* **Review notes** (*App Review Information > Notes*), to adapt: *"Nuqati is used only by employees of our client companies (fleet
  drivers, bus passengers and their managers). Accounts are created by each company's administrator; there is no sign-up. Demo company:
  …; demo driver Iqama/ID and password: …; demo company admin (manager app) e-mail and password: …"* Keep those demo logins valid and
  give them a password the reviewer does not have to change (an administrator-set temporary password makes the app ask for a new one).
* **Review needs a demo login.** Apple tests the app with real credentials: prepare a demo company and driver account that stays valid and
  put the Iqama/ID and password in *App Review Information*. Without it the app is rejected.
* **Why the app asks for Always location** (paste into *App Review Information > Notes*, adjust as needed): *"Nuqati Driver is used by drivers of
  fleet companies. It records each driving trip automatically, including with the screen locked, to calculate driving-safety points and show the
  fleet manager the trip route. Location is used only while the driver is signed in, and only for the fleet company he works for. The driver can ask
  for Privacy Mode, which pauses tracking when the fleet company approves it."*
* **A privacy policy page with a public URL** is required for the listing. `docs/PRIVACY_SECURITY.md` is internal; the policy must be published on
  a web page.
* **App Privacy ("nutrition label") answers** to start from, to be confirmed with your policy: Precise Location (collected, linked to the user,
  not used for tracking, purpose App Functionality); Photos (vehicle handover photos: same answers); Contact/Identifier info (name, Iqama/ID,
  phone as used for sign-in); Device ID (the app's installation id and the notification address Apple gives the phone: collected, linked to the
  user, not used for tracking, purpose App Functionality); Diagnostics (App Diagnostics, if uploaded). The app does not track users across other companies' apps or websites.
* **Account deletion.** Not offered in either app. Apple requires in-app account deletion only for apps where people create accounts in the
  app; here there is no sign-up in the apps: every account (driver or Company Admin) is created and managed by the company. A Company Admin
  deactivates an account in the dashboard, and a person who wants their data erased asks their company, which handles it as in
  `docs/compliance/DATA_SUBJECT_REQUESTS.md` section 5 (trip and safety records are company records kept per the retention schedule). If
  you add self-registration, in-app deletion becomes required.
* **Encryption export question**: answered by `ITSAppUsesNonExemptEncryption = false` in the app (only standard HTTPS is used).
* Apple requires builds made with the current Xcode / iOS SDK (the GitHub macOS runner image provides it) and, from iOS 27 builds on, the UIScene
  lifecycle, which this project already uses.

## 7. Known limits and what is not verified

* **Never run on a real iPhone.** CI proves build, start-up and wiring on a simulator (section 4). Background tracking, the permission
  dialogs on a real device, camera and notifications are unproven until section 5 is done.
* **The simulator cannot answer system dialogs.** Anything that opens one at start-up (notifications, location) hangs the test; the app therefore asks for permissions only from *Check tracking permissions*, after the sign-in screen.
* **`release-ios.yml` has run once** (2026-12-01). The app built, and signing stopped with `Invalid authentication key credential specified
  (CryptoKitASN1Error.invalidPEMDocument)`: the key secret had arrived changed. The workflow now repairs and checks it (section 2). The steps
  after signing (the upload) have not run yet. The usual first-time failures are a wrong Team ID, an API key without *Admin* access, or a
  bundle id that is not registered. The error text from Apple is printed in the log.
* **A closed app is started again by iOS, not by Nuqati (item 19).** The recorder keeps the app alive with continuous location updates, and
  asks iOS to start it again if iOS ends it: significant-location-change monitoring and a 150 m fence around where the phone is parked
  (both need *Always*). It cannot be tested without a device. After the driver swipes the app away, Apple's documentation says location
  monitoring still starts it, but developers report that iOS 26 does not; the diagnostics (`IOS_WAKE_STATE`, `IOS_WOKEN_BY_LOCATION`) show what
  your iPhone does. A trip begun while the app is closed is recorded on the phone and uploaded when the app next runs (opening it is enough):
  no Flutter screen exists while the app is only woken, and starting a second Flutter engine for it was judged riskier than the delay.
* **A swiped-away app (items 19, 26 and 27).** An iPhone app cannot restart itself as the Android service does: only iOS starts it, through location services. The recorder holds all of them (significant change, two exit circles, visits, and from iOS 17 the background activity session with live updates, from iOS 18 the service session). Apple's engineers say these start an app removed from the app switcher; a developer report says iOS 26 does not. Item 27 shows what your iPhone does. Where iOS does not, the notice of item 26 is what remains. After a restart of the phone nothing starts until the first unlock.
* **Notifications are shown with the app open (item 24)** by `NuqatiNotificationPresenter`. If a banner is missing, the diagnostics line `IOS_TRIP_LIVE ... presenter=false` means something took the notification centre over and the recorder has not yet taken it back (it does so within 2 seconds); `notifications=denied` means iOS settings.
* **Geofence alerts on the iPhone (item 20)** follow the Android rules: accurate fixes only, a crossing during a recorded trip, the first fix
  only sets the starting state. The server records the crossings from the uploaded points as before; the phone only warns the driver.
* **Notifications with the app closed need the Apple push key on the server** (`docs/OPERATIONS.md` section 14). Until it is set, nothing is sent and the app shows a message when it is opened, as on Android. A notification only says that there is a new message (it passes through Apple and is shown on a locked screen); the message is read in the app. The app asks Apple for the phone's address at every start, even when the driver has not allowed notifications: showing them is the driver's choice in iPhone Settings. The Push Notifications capability is added to the App ID by Xcode when the build is signed (`Runner.entitlements`, written by `ops/ios/prepare_ios_project.py`); if the TestFlight run stops at signing with a message about push, enable *Push Notifications* for `sa.alriadah.nuqati.driver` under *Identifiers* at developer.apple.com and run it again. Not verified against real Apple from the build machine: the first real test is item 13 above.
* **Low Power Mode cannot be switched off by the app.** iOS has no call for it, and Apple does not allow opening the Battery page of Settings, so the app detects it, shows a banner and a prompt that explain how to turn it off, opens the Nuqati page of Settings, and the recorder posts a notice if it is turned on while the app is closed. iPhone turns it on again by itself at 20% battery. What does work for drivers: in the **Shortcuts** app, *Automation > App > Nuqati > Is Opened* with the action *Set Low Power Mode: Off* (choose *Run Immediately*); we have not tried this on a device. Location updates keep running in Low Power Mode, but iOS slows down background network and refresh work, which is why the app asks.
* **The driver app is iPhone only** (`TARGETED_DEVICE_FAMILY = 1`): it still installs on an iPad, in a phone-sized window. The manager app keeps the iPhone and iPad template.
* **Google Play in-app updates are Android only**; iOS updates come through TestFlight / the App Store.
* The icon is a redraw of the existing mark. The description and keywords exist (`ops/ios/store_listing/driver/`); the screenshots do not, and the age rating and App Privacy answers are given by hand (`docs/STORE-LISTING.md`).

## 8. How the pieces fit

| Path | Purpose |
|---|---|
| `ops/ios/prepare_ios_project.py` | Prepares a freshly generated Xcode project (plist, bundle id, Podfile macros, app delegate, privacy manifest). Tested in `backend/test_ios_prepare_project.py` against the real generated files in `ops/ios/fixtures/`. |
| `.github/actions/ios-project/action.yml` | The one place that generates and prepares the project; used by all three iOS workflows. |
| `.github/workflows/ci-ios.yml` | Pull-request check: build and start both apps on a simulator. |
| `.github/workflows/build-ios.yml` | Manual: simulator app and unsigned device app (driver or manager). |
| `.github/workflows/release-ios.yml` | Manual: signed build to TestFlight. |
| `driver_app/ios_native_tracking/` | The Swift CoreLocation recorder and the app delegate that installs it. |
| `driver_app/integration_test/`, `manager_app/integration_test/` | The simulator start-up tests. |
| `ops/ios/make_ios_icon.py`, `*/assets/nuqati_icon_ios.png` | The 1024 px opaque icon (Apple rejects transparency). |
| `ops/ios/PrivacyInfo.driver.xcprivacy` | Apple's privacy manifest for the driver (location and photos collected, UserDefaults reason). |
