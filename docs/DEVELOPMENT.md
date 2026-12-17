# Development guide

How to run, test and change Nuqati. For what the system is, read [`ARCHITECTURE.md`](ARCHITECTURE.md) first.

## 1. Prerequisites

| Tool | Version | Needed for |
|---|---|---|
| Docker + Compose v2 | any recent | local PostgreSQL and API (`make up`) |
| Python | 3.12 (same as the Dockerfile) | running tests without Docker |
| Node.js | 22 (same as `web/Dockerfile`) | the web dashboard |
| Flutter | stable | only if you want to analyze the apps locally; CI does it otherwise |

## 2. Run it locally

```bash
make up         # PostgreSQL 16 + API on http://127.0.0.1:8000, interactive API docs at /docs
```

The interactive API docs exist only locally: `docker-compose.yml` sets `NUQATI_ENABLE_API_DOCS=1`, and
the production `compose.yml` never does (without the variable `/docs`, `/redoc` and `/openapi.json` answer 404).

**Use `make up`, not a bare `docker compose up`.** The repository has two Compose files and
Compose prefers `compose.yml`, which is the **production** stack and aborts without production
variables. The local stack is `docker-compose.yml`; the Makefile names it explicitly.

Create the first super admin (interactive prompt, password of 12+ characters):

```bash
docker compose -f docker-compose.yml exec api python -m app.bootstrap_admin
```

Start the dashboard (the API allows `http://localhost:5173` and `http://127.0.0.1:5173` in local mode):

```bash
cd web && npm install && VITE_API_BASE_URL=http://127.0.0.1:8000 npm run dev
```

Set `VITE_MAPTILER_API_KEY` too if you want map tiles; without it the maps show a warning.
Local defaults (database credentials, a development-only auth secret) are in `docker-compose.yml`
and are not secrets. Never reuse them anywhere shared.

## 3. Tests

```bash
make install    # pip install -r backend/requirements-test.txt (use a virtualenv)
make test       # everything that needs no server, about a minute
make hygiene    # only the repository-layout checks, a second
make test-pg    # API integration tests against a throwaway PostgreSQL (below)
```

What the backend test files cover:

| File | Kind | What it protects |
|---|---|---|
| `test_repo_hygiene.py` | layout | no `mobile/` path, no root clutter, no committed bytecode / keystores / `.env` / private keys, Docker inputs exist, workflow paths exist |
| `test_handover_integration_contract.py`, `test_native_tracking_regression_contract.py`, `test_safety_counts_trip_number_contract.py`, `test_driver_vpn_queue_contract.py` | source contracts | assert that Kotlin, Dart, Python and workflows still agree on names and rules (sampling interval, cooldowns, trip numbering, failover rules) |
| `test_company_one_page_editor.py` | source contract | company editor saves in one request |
| `test_user_one_form_contract.py` | source contract | the ONE dashboard page that adds a user (and sends the invitation) and edits a user (`web/src/UserEditPage.tsx`, rules in `userFormUi.ts`, opened from `App.tsx`): what adding sends equals the server's `InvitationIn`, what editing sends equals `UserEdit` (never an e-mail), the limits and roles equal the server's, the old inline add form and its unused helpers are gone, only a super administrator gets the button, a new user has no status or two-step section, and the browser workflow runs `web/scripts/check-user-form.mjs` (real Chrome: add and edit, the roles on offer, the company sent, refusals, Cancel, Arabic, phone width; two broken controls must fail). The rules are tested in plain Node by `web/tests/user_form.test.ts`. Locally without `node_modules`: `NQ_CHECK_BUNDLER=esbuild NQ_NODE_PATH=<folder with react, react-dom, esbuild> node scripts/check-user-form.mjs` |
| `test_security_runtime_units.py`, `test_driver_device_session_units.py` | unit | role checks, auth throttling, driver token / device-lock validation |
| `test_vpn_connection_alerts.py` | unit | 60 s / 5 min / 15 min connectivity alert policy |
| `test_security_guards.py` | source contract | the exact list of routes that need no login; SQL text only assembled in reviewed places; no `eval` / `shell=True`; sensitive handlers keep their audit calls and never audit secrets; docs off in production |
| `test_terms_pages_contract.py` | source contract | the terms of use pages (`web/public/terms/`): both languages, served by Caddy, linked from the privacy pages and the dashboard sign-in, every `[TO FILL]` highlighted and the draft kept out of search engines |

| `test_gps_retention_logic.py`, `test_gps_retention_postgres.py` | unit + API (PostgreSQL) | the GPS clean-up (`app/gps_retention.py`): off unless `NUQATI_GPS_RETENTION_DAYS` is set, a value it cannot trust or shorter than 120 days deletes nothing, a dry run only counts, a real run deletes the points and receipts of trips that ended before the cut-off and old tracker points and nothing else (never an active trip), one audit row without a place |
| `test_security_units.py` | unit | audit helper (what is stored and what is filtered, never raises); secret-rotation window |
| `test_vehicle_handover.py` | API (SQLite) | handover receive / return, flags, authorization |
| `test_web_tour_contract.py` | source contract | the first-login tour (`web/src/tourSteps.ts`): every step in English and Arabic, every target element exists in `App.tsx`, roles are real. To add a step, add it to `TOUR_STEPS` and, if it points at a new element, give that element `data-tour="..."` |
| `test_web_row_menu_contract.py` | source contract | the three-dot row menu (`web/src/RowMenu.tsx`) and the Odometer tabs inside Maintenance Alerts: every table with row actions uses `RowMenu`, the menu keeps its keyboard handling and its "drawn on top / never opens the row" rules, the Odometer page is not back. How the menu looks and behaves on screen is checked by `web/scripts/check-ui-components.mjs` in the workflow "Web UI in a real browser" |
| `test_web_messages_recognition_contract.py` | source contract | the Messages and Driver Recognition tabs (`web/src/Messages.tsx`, `Recognition.tsx`, `recognitionUi.ts`): every API path they call is a route that exists, both tabs are manager-only and keep the six sidebar groups, sending, publishing and revoking ask first (revoking and excluding need a written reason), message text is shown as plain text, English and Arabic with right-to-left. The rules the screens use are tested in plain Node by `web/tests/ui_logic.test.ts` (`cd web && node --experimental-strip-types --test tests/*.test.ts`, Node 22, no install). The printable certificate (`web/src/Certificate.tsx`, `certificate.css`) is checked in a real browser by `web/scripts/check-certificate.mjs` (workflow "Web UI in a real browser": measures four certificates, checks the dialog, prints to PDF and requires exactly one A4 landscape page without the toolbar; controls must fail). Locally without `node_modules`: `NQ_CHECK_BUNDLER=esbuild NQ_NODE_PATH=<folder with react, react-dom, esbuild> node scripts/check-certificate.mjs` |
| `test_web_service_records_contract.py` | source contract | the Invoices and warranty section of Maintenance (`web/src/ServiceRecords.tsx`, `serviceRecordsUi.ts`): every API path it calls is a manager route that exists (never the driver's, never a delete), its limits (950 KB, 3 and 6 files, 240 and 300 characters, 120 months, the five services) equal the server's, it is offered to the three dashboard roles only and remounts per company and vehicle, files are fetched with the login token and never kept or linked, voiding needs a reason, an old answer cannot replace the current list, Arabic uses logical CSS properties, and the browser workflow runs its check |
| `test_driver_service_records_contract.py` | source contract | the driver app's Periodic maintenance page (`driver_app/vehicle_maintenance.dart`): it calls only routes the server has, its limits and kinds equal the server's, nothing is stored on the phone, the button sits next to the handover button, every build copies and analyzes the file |
| `test_driver_redesign_contract.py` | source contract | the redesigned Periodic maintenance and Vehicle handover screens: the handover still calls only the server's routes and sends exactly the server's model and values, every server word is shown in three languages (no raw codes), online-only is unchanged, the constructors are unchanged, the shared widgets sit above the icon painter, CI runs the new tests |
| `test_dependabot_config.py` | source contract | `.github/dependabot.yml`: Vite and `@vitejs/plugin-react` are one npm group (each alone fails the web build), Python minor and major updates are ignored for the backend image (the hashed lock file is made for one Python, which `test_lock_files.py` checks), and the Dockerfile, the lock file, `ci.yml` and `security.yml` still agree on that Python |
| `test_driver_inbox_contract.py` | source contract | the driver app's message inbox (`driver_app/driver_inbox.dart`): routes and query parameters equal the server's, the screen and the tracking service both check for messages, both login paths start the polling, one notice per message and per driver, notification ids do not collide, every build copies and analyzes the file |
| `test_driver_awards_contract.py` | source contract | the driver app's My awards page (`driver_app/driver_awards.dart`): the routes and methods equal the server's, the page reads exactly the fields the server sends and writes only `hide_name`, a colleague's certificate number and private fields are never part of the honour roll, nothing is stored or logged on the phone, the score model and the names equal the server's and the dashboard's, the button, and every build copies and analyzes the file |
| `test_vehicle_class_contract.py` | source contract | the vehicle class (LV/HV): the model column and its check, the API schemas, migration `0006` and the web screens (add form, editor, list filter, live card) agree |
| `test_vehicle_one_form_contract.py` | source contract | the ONE dashboard page that adds a vehicle and edits a vehicle (`web/src/VehicleEditPage.tsx`, rules in `vehicleFormUi.ts`, opened from `App.tsx`): what adding sends equals the server's `VehicleCreate`, what editing sends equals `VehicleEdit`, the old inline add form and its six states are gone, the Add button is for super administrators and company administrators only, the year and odometer limits equal the server's, and the browser workflow runs `web/scripts/check-vehicle-form.mjs` (real Chrome: add and edit, who can be chosen as driver, refusals, Cancel, Arabic, phone width; two broken controls must fail). The rules are tested in plain Node by `web/tests/vehicle_form.test.ts`. Locally without `node_modules`: `NQ_CHECK_BUNDLER=esbuild NQ_NODE_PATH=<folder with react, react-dom, esbuild> node scripts/check-vehicle-form.mjs` |
| `test_vehicle_catalog_contract.py` | source contract | the make / model / year drop lists of the vehicle page: `web/src/vehicleCatalogData.ts` equals what `ops/vehicle_catalog/build_catalog.py` makes from `light.txt`, `heavy.txt` and `third_party.json` (regenerate with `python3 ops/vehicle_catalog/build_catalog.py`), every name fits the 120 characters the server stores, the open data is credited with its MIT licence, the page asks type, make, model, year in that order and each list ends with *Other*, and the vehicle is still stored as one text. The rules (which make is in which list, how a choice becomes the stored text and back) are tested in plain Node by `web/tests/vehicle_catalog.test.ts` |
| `test_account_type_contract.py` | source contract | the account type (company or individual): model, migration `0008`, API schemas, the one rule that differs (a driver of an individual needs no site), the web screens and the CI pins agree |
| `test_driver_one_form_contract.py` | source contract | the ONE dashboard page that adds a driver and edits a driver (`web/src/DriverEditPage.tsx`, rules in `driverFormUi.ts`, opened from `App.tsx`): what adding sends equals the server's `DriverOnboarding`, what editing sends equals `DriverEdit` (never a company transfer), every limit and the phone rule equal the server's, a site is asked for and sent only for a company's driver, the old inline add form and its states are gone, the Add button is for the three roles the server allows, the temporary password is typed into a password box and kept nowhere, and the browser workflow runs `web/scripts/check-driver-form.mjs` (real Chrome: add and edit, an individual's driver, refusals, Cancel, the sign-in controls, Arabic, phone width; two broken controls must fail). The rules are tested in plain Node by `web/tests/driver_form.test.ts`. Locally without `node_modules`: `NQ_CHECK_BUNDLER=esbuild NQ_NODE_PATH=<folder with react, react-dom, esbuild> node scripts/check-driver-form.mjs` |
| `test_certificate_check_contract.py` | source contract | the QR code, the issue date and the public check page: the route the page calls exists and answers only four fields, it is on the reviewed public and throttled lists, the certificate alphabet is the same on the server and in the web, the QR encoder makes no network call, the files and the CI steps are in place |
| `test_class_thresholds_contract.py` | source contract | the class values table and migration `0007`, the settings API, the phone policy, the trip checks, every score and report, and the web screen agree; nothing may read the single company-wide speeding limit |
| `test_speed_limits_units.py` | unit | the per-trip speeding limit helper (`app/speed_limits.py`) |
| `test_web_trip_dialog_contract.py` | source contract | Historical tracking's trips table and trip dialog (`web/src/TripsTable.tsx`, `TripDialog.tsx`, `tripDialogUi.ts`): the dialog names exactly the event kinds the server stores and reads harsh values like the configuration screen, the three old blocks do not come back, neither component fetches, every route the screen calls exists, deleting keeps its safeguards, the modal behaviour, one comparison limit, and the browser check is in CI |
| `test_live_share_removed.py` | source contract | live-location sharing stays removed: no live-share code in the backend or web, no public route in live tracking, and the Request position button is still on the vehicle card |
| `test_driver_gps_diagnostics_contract.py` | source contract | the driver app's GPS diagnostics (`driver_app/main.dart`): the stale-monitor false alarm stays off when native tracking is primary, the native timeline is copied into the uploaded log before each upload, only numbers and fixed words leave the phone, and the codes fit the backend rules. The Dart itself is compiled by the "Driver app analyze" job |
| `test_play_upload.py` | unit | the Google Play upload script (`ops/android/play_upload.py`) against a fake Google: the sign-in token's RS256 signature, edit -> upload -> track -> commit, production as a draft, the draft-app fallback, a retry on 503, the edit deleted on a refusal, hints for 403/404, nothing sent for a file that is not a bundle, no key or token in the output, inert without the secret |
| `test_play_upload_contract.py` | source contract | the two Android release workflows: the `play_track` choice, the upload step after the draft release and before the keystore is removed, the secret only through `env`, no third-party action |
| `test_driver_in_app_update_contract.py` | source contract | the driver app's Google Play in-app update (`driver_app/main.dart`): the decision function is run against a table of cases (normal -> background download, priority 4 or 7 days stale -> blocking), nothing is offered during a trip, only on Android, throttled, only a sanitised error code is logged, texts in three languages, diagnostics codes fit the backend. Play itself can only be tried on a Play-installed copy |
| `test_driver_adaptive_layout_contract.py` | source contract | `driver_app/nuqati_adaptive.dart` is used by `main.dart`, no fixed ring/card/button size returns, every driver build workflow copies every Dart file `main.dart` imports, the home screen's gaps/bars/big numbers follow `NuqatiScreen`, the shorter texts (and their Urdu entries) stay, the Driving tab is the one-page `NuqatiDrivingBoard` (no scrolling list, sizes from the space it is given, scroll only as a fallback, the gauge colours and limit tick). The layouts themselves are rendered by Flutter in CI: `driver_app/test/adaptive_layout_test.dart` (9 screens incl. a small iPhone and a phone held sideways x 6 font sizes x 3 languages; ring, tiles, driver card) and `driver_app/test/driving_board_test.dart` (11 screens x 5 font sizes x 3 languages: the Driving page, no overflow, no scrolling on a normal phone, notes reachable when it must scroll) |
| `test_driver_settings_layout_contract.py` | source contract | the Settings tab: the two notification switches keep their explanation behind an "i" that closes itself after 8 s, the vehicle buttons live in the pull-down panel (Settings tab, both phones) and come back hidden, one language bar (also on the sign-in screen) whose words never wrap, the profile card, the grouped actions. The pieces are rendered by Flutter in CI: `driver_app/test/settings_widgets_test.dart` (8 screens x 4 font sizes x 3 languages) |
| `test_ios_foreground_notifications_contract.py` | source contract | the iPhone notification presenter (banner, list and sound with the app open; remembers the delegate it replaces and hands taps on; installed at launch, before every post and on every status call), every recorder notification through one marked helper, the trip-completed notice (same words as Android, honours the alerts switch, skips old trips) and the "recorder stopped" notice (scheduled ahead, moved every 30 s, removed at trip end, stop and sign-out); the app no longer posts a duplicate |
| `test_app_icon_contract.py` | source contract + pictures | the logo is built into the apps: the Android launcher icon is an adaptive icon (navy colour + the mark alone on a transparent square, inside the 66 dp safe circle) in both apps and in every workflow that generates it, the same mark as the iOS icon, no reference left to the old small picture, the Dart `NuqatiMark` painter uses the generator's measurements in both apps, and the browser favicon is the same mark as a vector. `driver_app/test/nuqati_mark_test.dart` paints the widget in CI and compares it with the icon |
| `test_ios_prepare_project.py` | script (real fixtures) | `ops/ios/prepare_ios_project.py` applied to the files Flutter generated for iOS: Info.plist texts and modes, bundle ids, Podfile permission macros, the UIScene app delegate, the privacy manifest registered in the Runner target, running twice changes nothing, and a template it does not understand is refused |
| `test_ios_workflows_contract.py` | source contract | the iOS CI / build / release workflows and the composite action, the simulator smoke tests (what they check and that the screens still contain it), no IPA or key kept in the public repo, the 1024 px opaque icons. The iOS app itself is started on a simulator by `ci-ios.yml` |
| `test_ios_api_key.py` | script (real keys) | `ops/ios/store_api_key.py`: the App Store Connect key from the GitHub secret to the file Xcode reads. Real P-256 keys damaged the ways a paste damages them (line endings, lines run together, no BEGIN/END, quotes, base64 of the file) come out identical to Apple's file; an ID, a file name, a cut key, an RSA key or nothing is refused with a sentence and without any part of the key in the log; owner-only file; the release workflow uses it |
| `test_push_logic.py` | unit (real keys, fake Apple) | `app/push_logic.py`: the Apple push key in every form a pasted key arrives in, the settings and their error sentences, the signed token (verified with the public key), the notification text in three languages that never carries the message, how Apple's answers are read, retries and the log never holding an address |
| `test_push_contract.py` | source contract | the push table (one new table, unique token, cascade), CI pinned to the newest revision, `httpx[http2]` locked with hashes, the send after the commit and unable to raise, no key / address / text reaches a log line, every `NUQATI_APNS_*` setting in compose, the example file and the operations guide |
| `test_push_postgres.py` | API (PostgreSQL, fake Apple) | registering, moving a phone, the ten-phone limit, sign-out, every state of the server's test route, a message reaching exactly the phones of the drivers addressed without its text, a failing Apple never failing the send |
| `test_fcm_logic.py` | unit (real RSA key, fake Google) | `app/fcm_logic.py`: reading the service-account key (JSON, base64, raw line breaks), the sign-in token's RS256 signature, the notification (channel, tag, no message text, three languages), Google's answers (only `UNREGISTERED` forgets a phone; a 5xx, 429 or 401 is retried, a 401 renews the access token), the token cache |
| `test_prepare_firebase.py` | unit | `ops/android/prepare_firebase.py`: Gradle dependency and minSdk edits (repeatable), the manifest defaults, reading `google-services.json` for the package, the resource file, strict (release) and lenient (test APK) behaviour, nothing secret in any message |
| `test_driver_push_contract.py` | source contract | the iPhone side: Swift asks Apple and hands the address to Dart, Dart registers at the inbox check and unregisters before sign-out, the channel and server names match, every build copies and tests the library, the entitlement and privacy answers |
| `test_driver_ios_fixes_contract.py` | source contract | the iPhone fixes of December 2026: the new Dart library is copied, analysed and tested by every build; the home hides messages / vehicle / awards behind the pull-down (iPhone and Android); Low Power Mode is watched, shown on every screen, asked about but never while driving; the Swift recorder warns when it is turned on; the layout uses the safe area and the page width; the driver project is iPhone only; the workshop request no longer asks about the location. Flutter itself runs `driver_app/test/driver_help_test.dart` in CI |
| `test_driver_android_matches_ios_contract.py` | source contract | the designs that only the iPhone had are on Android too: no page decides its layout by platform; the home pull-down panel (and the list that listens for it) on both phones; the GPS sign is tappable and follows the recorder's status on both (the app's own GPS watchdog stays off where the recorder owns the GPS); the GPS explanation names Android's setting on Android; the power-saving banner on both (Low Power Mode on iPhone, Battery Saver on Android) with Android's own settings page and no ten-minute repeat. Flutter runs the widget tests in CI |
| `test_ios_upload_ids_contract.py` | source contract | the iPhone upload queue: every id the phone makes (`ios_0001`, from 1000 on unchanged) against the server's real minimum and maximum, the rename of points already queued, a request-check 422 set aside instead of blocking the queue, the recorder's time-step rule and the numbers-only `IOS_TRIP_LIVE` diagnostics line |
| `test_ios_locked_screen_contract.py` | source contract | the iPhone with the screen locked: one shared "after first unlock" storage and no other way to build one, the one-time move of old entries (order, put-back on failure, nothing secret logged, runs first and once), the simulator check |
| `test_ios_trip_end_alerts_gps_contract.py` | source contract | the iPhone recorder ends a trip by the clock (also with no usable fix), the countdown follows it, why a fix is not used is told apart, the GPS sign follows the recorder, every warning kind has the same three-language words in the recorder and the app, the app shows a fresh warning itself with the recorder's notification number, *Enable alerts* asks iOS first, the two Settings buttons are gone |
| `test_ios_background_start_geofence_contract.py` | source contract | the app delegate hands the launch to the iPhone recorder before any screen exists (and the project preparation requires it), the recorder asks iOS to start the app again (significant-change updates and a 150 m fence placed at every stop, all switched off together), a trip begun while the app is closed tells the driver, the iPhone recorder judges the policy zones (circle and polygon, accurate fixes, crossing during a trip) with the words of the Android recorder and the app, the app shows each recent warning and each crossing once, the status carries peaks and limits |
| `test_concept_reports.py` | API (in-memory SQLite) | report suite queries and Excel / CSV / PDF export |
| `test_mfa_units.py` | unit | two-step sign-in: TOTP against the RFC 6238 test vectors, replay refusal, encrypted secrets and key rotation, recovery codes, guessing lock, settings checks, step tokens |
| `test_auth_runtime_postgres.py` | API (PostgreSQL) | login, scoping, drivers, maintenance; imports `app.main`, so it proves the app boots on PostgreSQL |
| `test_staff_only_accounts_contract.py` | source contract | staff-only accounts: no sign-up route, migration `0030` and the `must_change_password` mark set and cleared in the right places, the dashboard refused with `password_change_required` while drivers are not, deactivation / inactive / archived / new Iqama ending every session, the unlock clearing the right sign-in limits within the administrator's scope, the driver app's required change, the web strings and the store-listing docs |
| `test_staff_accounts_postgres.py` | API (PostgreSQL) | the same end to end: old tokens and the keep-signed-in cookie refused after deactivation even once the account is back on, drivers signed out when switched off or given a new Iqama, the reset link e-mailed within scope and throttled, unlock after a real block, the forced password change for dashboard users and drivers, impersonation not blocked |
| `test_announcement_logic.py` | unit | manager messages to drivers: text cleaning (control and direction-override characters, length), time zones, audience choice (all, sites, chosen drivers), who receives, categories match the database constraint |
| `test_announcements_postgres.py` | API (PostgreSQL) | announcements end to end: who may send, exactly who receives (active, with an app account, own company), audience fixed at send time, inbox per driver, read tracking, retract, expiry, company separation, audit rows without the text, cascades |
| `test_recognition_logic.py` | unit | monthly driver recognition rules: eligibility and its reasons, direction of the two score models, ties and joint ranks, honour roll, "most improved", fingerprint, month and publishing date, certificate numbers, default announcement text in English, Arabic and Urdu |
| `test_service_records_logic.py` | unit | the rules of service records with no web framework: kinds, warranty from months or an end date and its `expiring` boundary, the driver's current odometer versus the manager's past one, files accepted only by their own bytes (JPEG, PNG, PDF) and their size and count limits, plain-text detail and the required void reason |
| `test_recognition_postgres.py` | API (PostgreSQL) | recognition from real trips and events through the monthly report: ranking and exact-penalty tie-break, exclusions, publish once with a fingerprint, certificates, revoke, honour roll and name opt-out for drivers, announcing the best driver, Flexible RAG direction, company separation, audit without names or reasons |
| `test_service_records_postgres.py` | API (PostgreSQL) | vehicle service records: a driver adds a battery or tyres with the current odometer, invoice and warranty (the vehicle's odometer and the tyre schedule move up; a refused record changes nothing), a record without an invoice is flagged and the driver adds it later, a driver sees only the vehicle he is linked to and the papers stay with the vehicle (the next driver who receives it opens the files of every record, the earlier driver loses access, a voided record's files close, nobody can add to a record that is not his), the existing "service done" flow adds to the history, a manager records a past service or attaches an invoice to a driver's record, voiding needs a reason and keeps the record, roles and companies are kept apart, a vehicle with records cannot be deleted and the company deletion preview counts them, the audit trail never holds files or text |
| `test_photos_logic.py` | unit (real image files) | the rules of driver and vehicle photos with no web framework: a real JPEG (baseline, progressive, grey, CMYK, with an EXIF thumbnail) or PNG is accepted and measured, a renamed file, a cut-off file, a huge canvas, a file over 600,000 bytes and a bad base64 text are each refused with a plain sentence that never repeats the file |
| `test_photos_contract.py` | source contract | the photo tables and migration `0009`, the eight routes with their roles and rate limit, the private no-store answer, what is audited (sizes only, never the picture), the browser using the same limits as the server and keeping the picture only in memory with the sign-in in a header, the driver and vehicle pages handing a new photo up, and the workflow steps |
| `test_photos_postgres.py` | API (PostgreSQL) | photos end to end on a real database: who may set, read and remove a driver's and a vehicle's photo, another company and a missing record answering alike, replacing and removing, the refused files, the audit rows, a photo going with its driver or vehicle, and nothing from a photo in the other answers |
| `test_billing_logic.py` | unit | the rules of subscriptions with fixed dates and no framework: the trial and its end, the standing at every moment (off, free, trial, active, overdue, paused, ended), when the next invoice is issued, the quote for 1, 3 and 12 months with discount and tax rounded half up, the checks of every setting and of a payment, a huge number refused in words |
| `test_billing_contract.py` | source contract | the three tables and migration `0010`, the eleven routes with their roles, nothing about a card or bank stored, the audit (never the payment reference), the one global check that pauses changes (only for company managers, never for drivers or the super administrator, never for sign-in, the account or billing), the rules kept apart from the database code, billing off by default; on the dashboard side every path the pages call is a route, the limits, periods, payment methods and statuses equal the server's, the menu entry and the banner are for the right roles, the 402 sentence is recognised, and the browser workflow runs `web/scripts/check-billing.mjs`. The words and checks are tested in plain Node by `web/tests/billing.test.ts`. Locally without `node_modules`: `NQ_CHECK_BUNDLER=esbuild NQ_NODE_PATH=<folder with react, react-dom, esbuild> node scripts/check-billing.mjs` |
| `test_billing_postgres.py` | API (PostgreSQL) | subscriptions end to end on a real database: billing off changes nothing, a trial starting once, an invoice issued before the period for the vehicles of that day, paying it, the period chosen, cancelling and continuing, the pause (402 for a manager's change, never for reading, billing, sign-in, a driver or the super administrator), starting again, a per-company price and exemption, who may do what, the audit rows, and invoices going with their company |
| `test_vehicle_class_postgres.py` | API (PostgreSQL) | the vehicle class: new vehicles are LV unless HV is chosen, other values are refused, changing it is saved and audited, only company admins of the same company may change it, the database refuses a wrong value, the live snapshot carries it |
| `test_account_type_postgres.py` | API (PostgreSQL) | the account type: a company unless a super administrator chooses individual, bad values, who may create or change it, the audit detail, the database rule, a driver of an individual needs no site while a company's driver still does |
| `test_certificate_check_postgres.py` | API (PostgreSQL) | the public certificate check: valid for each award kind, exactly four fields and never a name, company, score or reason, revoked at once, a number typed loosely, unknown and malformed numbers answered the same, no sign-in, the throttle (429 with `Retry-After`) |
| `test_class_thresholds_postgres.py` | API (PostgreSQL) | event values per vehicle class: applying to all vehicles, LV only or HV only, bad values, roles, the database rules, the phone gets the values of the held vehicle's class, the server judges speed per trip vehicle, scores classify excessive speeding per class |
| `test_mfa_postgres.py` | API (PostgreSQL) | two-step sign-in end to end: enrolment, second step, recovery codes, lock, required roles, authenticator change, reset (button and `app.mfa_tools`), encrypted storage, fail-closed on a lost key |
| `test_security_audit_postgres.py` | API (PostgreSQL) | audit rows for sign-ins and edits, logout revokes the token, company-scoped audit endpoint, secret rotation end to end, API docs off |

**`test_security_guards.py` fails on purpose when you add a route without a login, build SQL text from a
new variable, or remove an audit call.** That is the review step: if the change is intended, update the list in
the test in the same pull request and say why. To make a new handler audit, call
`audit(db, 'thing.verb', actor=user, ...)` before its `db.commit()` (or `audit_commit(...)` after a commit that
you made yourself) and add it to `AUDITED_HANDLERS`.

**Source-contract tests compare strings in source files on purpose.** They are the only
automated link between the Dart / Kotlin code and the backend today. If you rename something
they pin, change the test in the same pull request and say why.

### PostgreSQL integration tests

```bash
docker run --rm -d --name nuqati-pg-test -p 5433:5432 \
  -e POSTGRES_USER=nuqati -e POSTGRES_PASSWORD=test-only -e POSTGRES_DB=nuqati_test postgres:16-alpine
export NUQATI_TEST_DATABASE_URL=postgresql+psycopg2://nuqati:test-only@localhost:5433/nuqati_test
make test-pg
docker stop nuqati-pg-test
```

The test refuses to run unless the URL is PostgreSQL and the database name contains `test`, so
it cannot touch real data. Never point it at production or staging.

## 4. Continuous integration

| Workflow | Runs on | Jobs |
|---|---|---|
| `ci.yml` | every pull request, pushes to `main` | **Backend tests**, **Web build**, **Docker, compose and Caddy**, **Backup and restore drill** (real PostgreSQL, the backup image, a restore and the failure cases, and the encrypted off-server copy with a real rclone: upload, verification, restore from it, wrong passphrases, a damaged copy, retention), **Worker health checks** (the real receiver and scheduler in containers, including a frozen receiver), **Migrations** (real PostgreSQL: a database built only by migrations, the application changes nothing in the schema and its models match it, adoption of an existing database, refusal, rollback of a failing revision, the container with migrations on, failing and off), **Load test (GPS ingestion)** (the real API container and PostgreSQL with 50 to 400 simulated phones, a backlog replay, an abusive client and exports during ingestion; tools in `ops/loadtest/`, see its README), **Lint (advisory)** |
| `ci-flutter.yml` | pull requests that touch `driver_app/` or `manager_app/` | **Driver app analyze**, **Manager app analyze** |
| `security.yml` | weekly (Monday), pull requests that touch dependency files, manual | **Python dependencies** (pip-audit), **Web dependencies** (npm audit), **CodeQL** (Python, JavaScript/TypeScript), **Secret scan** (gitleaks). Advisory: every job has `continue-on-error`, nothing blocks a merge or deploy; results are run artifacts |
| `build-*.yml` | manual (and, for debug APKs, pushes to `main` that touch an app) | release and debug builds; unchanged by Phase 0 apart from folder names |

Notes:

- **First run.** `ci.yml` and `ci-flutter.yml` were validated statically but had not run on
  GitHub when they were added. If the first run is red, read the log: it is either a typo in a
  workflow or a real problem the old process never checked (for example a TypeScript error the
  production Docker build would also have hit). Fix forward in a small pull request.
- **Lock files.** Both are committed, so CI and Docker install exactly the same versions (`test_lock_files.py` guards this).
  *Web:* `web/package-lock.json`, installed with `npm ci`; to change a dependency edit `web/package.json` and run
  `npm install --package-lock-only --ignore-scripts` with Node 22, then commit both files.
  *Backend:* edit the ranges in `backend/requirements.in`; `backend/requirements.txt` is generated from it and has the exact
  versions with SHA-256 hashes (`pip-compile --generate-hashes --strip-extras --no-emit-index-url requirements.in`, run with
  **Python 3.12**, the image's version, e.g. in `python:3.12-slim`). Never edit `requirements.txt` by hand. Dependabot updates both
  files together. If `test_lock_files.py` fails after a dependency change, the lock file is out of date.
  *Moving to a new Python* (for example 3.12 to 3.14) is a deliberate step, not a Dependabot base-image bump: change `FROM python:...` in
  `backend/Dockerfile`, the `python-version` lines in `ci.yml` (two) and `security.yml`, regenerate `requirements.txt` with that Python, and
  update the version checked in `test_lock_files.py`. Dependabot is told to skip Python minor and major updates for the backend image
  (`.github/dependabot.yml`); a bump on its own always fails `test_lock_files.py`. *Vite and `@vitejs/plugin-react`* are one Dependabot
  group, because Vite 8 needs plugin-react 6 and plugin-react 4 stops at Vite 6: they arrive together in one pull request.
- **Security checks are advisory.** Read the artifacts of the latest `security.yml` run now and then (the Python job
  also attaches the audited list of locked versions).
  The CodeQL job also tries to show results under *Security → Code scanning*; that needs a public repository or GitHub
  Advanced Security, so on a private repository without it only the downloadable SARIF file exists.
- **Lint is advisory.** Ruff runs with a minimal rule set (syntax errors, undefined names). To make
  it blocking, delete `continue-on-error: true` in the `lint` job once a run is clean.
- **Flutter checks are not "required".** Path-filtered workflows are skipped on other pull
  requests, and a skipped required check blocks merging.

## 5. Branches, reviews, releases

Rules are in [`../CONTRIBUTING.md`](../CONTRIBUTING.md). Settings to apply once in GitHub
(Settings → Branches → add rule for `main`):

- Require a pull request before merging, with at least 1 approval
- Require status checks: **Backend tests**, **Web build**, **Docker, compose and Caddy**
- Do not allow force pushes or deletion of `main`
- Do not allow bypassing the rule (including administrators), except for a documented hotfix

Apply them after the first green CI run, because a status check can only be selected once it has
reported at least once.

Mobile releases: run the signed-build workflows manually. Backend and web must be deployed from
the **same commit**; installed phones keep the API URL they were built with.

## 6. Changing the database

Since Phase 3.3 schema changes are **Alembic revisions**, not SQL in the application code.

**Making a change**

1. `cd backend && python -m app.migrate new "add vehicle colour"` creates a new revision file in `backend/app/migrations/versions/` named `0002_add_vehicle_colour` (the next number, pointing at the newest revision).
2. Write `upgrade()` with plain SQL: `op.execute("ALTER TABLE vehicles ADD COLUMN colour varchar(30)")`. Keep it additive. Never drop or rename a column or table that production data uses in the same release that stops using it; do that one release later.
3. Update the ORM model in `models.py` if the application reads the column through it (CI fails if a model has a table or column that no revision creates). Do **not** add `CREATE TABLE`, `ALTER TABLE`, `CREATE INDEX` or `create_all` to application modules: `backend/test_migrations.py` fails with "add an Alembic revision instead". Never edit a released revision (a test pins the baseline's checksum): add a new one.
4. Open a pull request. CI job **Migrations** applies your revision to a real PostgreSQL. A revision that fails halfway is rolled back completely (PostgreSQL DDL is transactional), but test the SQL on PostgreSQL yourself first (`make test-pg`); SQLite does not understand all of it.

**How it runs.** `python -m app.migrate` (the `api` container runs it before the API starts; `NUQATI_RUN_MIGRATIONS=0` skips it) applies every revision that is missing, one run at a time. `python -m app.migrate status` prints the current and the newest revision (exit 1 if they differ). `python -m app.migrate check` compares a database with the baseline schema.

**The baseline and the existing database.** Revision `0001` is the schema the application created by itself up to Phase 3.2 (`versions/0001_baseline.sql`, an exact `pg_dump` of a database built by the application's own start-up code, proven identical in Phase 3.3; a test pins the file's checksum, so it can never be edited). A database that already has Nuqati's tables but no `alembic_version` table (production, staging, your laptop) is **adopted**: it is compared with the baseline in a scratch schema that is always rolled back, and if it has every table and column it is only marked as revision `0001`. Nothing is created or changed. If something is missing it is refused with a list and the container does not start; a database that old can be brought up to date by starting the last version that still did this (commit `56c09fe`, the merge of Phase 3.3) once (it still creates missing tables and columns by itself). Since Phase 3.4 the application code no longer does that, so on a **new** database nothing exists until `python -m app.migrate` has run. The integration tests do this themselves; for your own SQLite or PostgreSQL scratch database run it first.

**Backups first.** Before the first run on a database that matters, make sure a backup exists ([OPERATIONS.md](OPERATIONS.md) section 3, [BACKUP_RESTORE.md](compliance/BACKUP_RESTORE.md)). Keep the same `NUQATI_PG_VOLUME_NAME` as the running stack: the default volume name is the historical staging name on purpose, because pointing Compose at a new name creates an empty database. See [`DEPLOY_COOLIFY.md`](DEPLOY_COOLIFY.md).

**Revision `0002`** (two-step sign-in: `user_mfa`, `user_mfa_recovery_codes`) is the first real revision. The first start of a release that contains it on a pre-Alembic production database does both in one run: it adopts the database at `0001` and then applies `0002`. CI proves exactly that (job **Migrations**, step "An existing database ... is adopted": nothing that existed changes, only objects of `0002` appear, and the result equals a new database).

**There is no `downgrade`.** A revision's `downgrade()` is optional; the baseline's refuses to run. Undo a bad change with a new revision, or restore the backup.

## 7. Mobile apps

The apps are built by CI from source files; see `driver_app/README.md` and
`manager_app/README.md` for the file map, the build-time settings and the secrets each workflow
needs. To work on them locally, generate a project the way CI does:

```bash
cd driver_app
flutter create --platforms=android --project-name nuqati_driver .
mkdir -p lib && cp main.dart nuqati_network.dart nuqati_adaptive.dart vehicle_handover.dart vehicle_maintenance.dart driver_inbox.dart driver_awards.dart nuqati_driver_help.dart driver_push.dart nuqati_home_test.dart lib/
flutter pub get && flutter analyze --no-pub --no-fatal-infos --no-fatal-warnings lib/main.dart
rm -f test/widget_test.dart && flutter test --no-pub test/adaptive_layout_test.dart   # layouts on many screen and font sizes
flutter test --no-pub test/driving_board_test.dart                                    # Driving page on one screen, any phone
flutter test --no-pub test/settings_widgets_test.dart                                  # Settings: profile card, language bar, switches, pull-down panel
flutter test --no-pub test/vehicle_maintenance_test.dart                              # Periodic maintenance page and form
flutter test --no-pub test/vehicle_handover_test.dart                                 # Vehicle handover page + shared building blocks
flutter test --no-pub test/driver_inbox_test.dart                                      # Message inbox: notices, page, layout
flutter test --no-pub test/driver_awards_test.dart                                     # My awards: awards, honour roll, hide-my-name switch, layout
```

Do not commit the generated `android/`, `ios/` and `lib/` folders from that run (and do not
rename the Kotlin package or `applicationId`) until the Phase 1 task below is done deliberately.

## 8. What Phase 0 did *not* do

Phase 0 is hygiene and a safety net. It deliberately did not touch application behaviour, so
these remain open and are the content of Phase 1 and later:

| Next | Why it is not in Phase 0 |
|---|---|
| Commit real Flutter projects with proper app IDs | Needs the Flutter SDK and device tests; changing `applicationId` or the Kotlin package affects installed apps |
| Split `App.tsx` into pages and `main.dart` into files (the backend `main.py` split is done, see `ARCHITECTURE.md` section 1a) | Large, behaviour-sensitive refactors that should be reviewed on top of this safety net |
| Run formatters once (Ruff / Black, Prettier, `dart format`) in a single commit, then add its hash to a `.git-blame-ignore-revs` file | Would rewrite lines of 300+ characters and bury real changes; do it alone |
| Make Ruff blocking; add ESLint / Prettier for `web/`; add real Dart tests (`flutter test`) | Needs the formatting commit and new dev dependencies (and a lockfile) first |
| Commit `web/package-lock.json` | Generated by the first CI run (see section 4) |
| Retention job, structured logging, a health check that tests the database | Behaviour changes with their own review. The retention proposal and the other compliance runbooks are in `docs/compliance/` |
