# Location tracking: data protection impact assessment — DRAFT

> **Status: draft for the owner and legal counsel.** Sections 1 to 5 describe what the code does as of 16 December 2026 (commit
> `213d094`), with the file that does it, so each statement can be checked. Everything marked **[TO FILL]** is a fact or a decision only
> the owner or counsel can give. The assessment is not in force until section 8 is signed. Review it whenever location features
> change, and at least once a year.

Why this document exists: continuous location tracking of employees is the highest-risk processing in Nuqati
([DATA_INVENTORY.md](DATA_INVENTORY.md) section 5), and the PDPL expects an impact assessment for processing of this kind (per public
legal summaries; counsel to confirm the exact obligation and the form SDAIA expects). A customer company that decides why its drivers
are tracked may need its own assessment; this one covers the platform and can be given to customers as a starting point.

| | |
|---|---|
| Controller(s) | [TO FILL: Nuqati's legal entity, and for each customer company whether it is the controller and Nuqati the processor, or joint controllers ([DATA_INVENTORY.md](DATA_INVENTORY.md) open item 2)] |
| Person responsible for this assessment | [TO FILL: name and role] |
| Data protection contact | [TO FILL: name; the public privacy policy gives privacy@al-riadah.sa] |
| Hosting provider and country | [TO FILL: see DATA_INVENTORY.md section 3] |
| Date of this version | [TO FILL] |

## 1. What location data is collected, when, and by what

| # | What | When | Stored in | Code |
|---|---|---|---|---|
| L1 | **Trip GPS points**: latitude, longitude, accuracy, speed, acceleration, GPS age and HDOP, time | Only while a trip is being recorded. About one point a second on iPhone, one every two seconds on Android. Recorded with the screen locked and the app in the background; kept on the phone while offline and uploaded later (a trip up to 90 days old is still accepted) | `driver_locations`, `mobile_gps_sample_receipts` | `backend/app/features/trips.py` (`Sample`, `_mobile_replay_days`); `driver_app/android_native_tracking/`, `driver_app/ios_native_tracking/` |
| L2 | **Safety events with their place**: speeding, harsh braking, acceleration and cornering, phone call and phone text while driving | During a trip, when the phone detects one | `driving_events`, `mobile_safety_observation` | `backend/app/features/trips.py`, `backend/app/harsh_events.py` |
| L3 | **Trip detection on the phone** (not uploaded): the app asks the operating system for location changes, a fence around the parked phone, visits and motion, so that a trip starts by itself | While the driver is signed in and location is allowed "Always" / "All the time", outside Privacy Mode | On the phone only. The heartbeat sent to the server every few minutes carries no position, only screen state, whether a trip is active and the age of the last GPS fix | `driver_app/ios_native_tracking/NuqatiIOSNativeTracking.swift`; `backend/app/features/mobile_audit.py` (`TrackingHeartbeatIn`: "No location data") |
| L4 | **Position on request**: a Super Admin, Company Admin or Fleet Manager asks for the current position of a vehicle's assigned driver; the app answers with one fresh fix (accuracy 100 m or better, at most 90 s old) | Any time the app is running and signed in, also outside a trip; the app looks for a request every 20 seconds. Not in Privacy Mode. **The driver is not shown that a position was sent** | `app_settings` (`live_request:<vehicle>`, `last_live_fix:<vehicle>`: the last answer, overwritten by the next) | `backend/app/features/live_tracking.py`; `driver_app/main.dart` (`pollLivePositionRequest`) |
| L5 | **Assistance request**: one position attached when the driver presses *Send request* (the dialog says so) | Only then | `workshop_assistance_requests` | `backend/app/features/assistance.py` |
| L6 | **SOS and crash check**: the position travels with an SOS alert, including one raised by the crash check ("Are you OK?" unanswered for 30 s). In the company's *trial* mode the phone reports a crash finding without telling the driver; the finding is audited without a place | Only then | `sos_alerts`; e-mail to the company's managers | `backend/app/features/crash_checks.py`, `backend/app/features/passenger_accounts.py` |
| L7 | **Passengers** (company bus riders): position at check-in, check-out and SOS, and at no other time | Only then | attendance tables, `sos_alerts` | `backend/app/features/passenger_accounts.py` |
| L8 | **Derived from L1**: geofence entries and exits, road-speed findings (stretches over the road's limit), "who was here" searches, route maps, distance and scores | Computed on the server from trip points | `geofence_visits`, `road_speed_findings`, `trips` | `backend/app/geofence_visits.py`, `backend/app/road_speed_check.py` |
| L9 | **Vehicle trackers** (optional Teltonika hardware): the vehicle's position from the device, independent of the phone | Continuously while the device reports | `telematics_points`, and the trips made from them in `vehicle_trips` (start and end position) | `backend/app/teltonika_receiver.py`, `backend/app/tracker_trips.py` |

Not collected: audio, video, contacts, messages, the content of other apps. For "phone text while driving" the Android app reads only
the *kind* of app in front (maps, Nuqati, home screen, dialer, other) through Usage access, never the app's name or content
(`driver_app/android_camera_activity/MainActivity.kt`).

## 2. Who can see it

| Who | What | Where |
|---|---|---|
| Company Admin, Fleet Manager of the driver's company | Live map, trip history and routes, safety events with places, geofence report, road-speed findings, position on request, SOS places, reports and exports | Dashboard, Nuqati Manager app (Android) |
| Representative of that company | Trip history map, road-speed findings, live map | Dashboard (`features/history_map.py`, `features/road_speed.py`, `features/geofence_zones.py`) |
| Workshop staff (Nuqati workshop role) | Live map of a chosen company (`_company_for_policy` in `features/geofence_zones.py`) | Dashboard |
| Super Admin (Nuqati) | All of the above for any company, after choosing it | Dashboard |
| Custom roles | Only less than the account type allows, page by page (`backend/app/access_control.py`) | Dashboard |
| The driver | Own trips and score; not other drivers' places (other drivers see the monthly honour roll only) | Driver app |
| Other companies | Nothing: every fleet route reads one company (`backend/test_company_isolation_*`) | — |
| Scheduled report recipients | Report e-mails with driver names and scores ([DATA_INVENTORY.md](DATA_INVENTORY.md) section 3) | E-mail |

Processors that see positions: the server host (everything). MapTiler sees the map area a dashboard user looks at, not driver names.
[TO FILL: confirm the hosting provider's country and contract, and whether any other provider receives positions]

## 3. How long it is kept

- Today every position (L1, L2, L5 to L9) is kept **until a person deletes the trip or the company**. No period is in force.
- A clean-up for GPS points (L1 and L9) exists as an open pull request, **off by default**: `NUQATI_GPS_RETENTION_DAYS`, at least 120
  days ([RETENTION_SCHEDULE.md](RETENTION_SCHEDULE.md) rule R1; proposed 12 months). Safety events keep their place under R2, still to
  be decided.
- Backups keep deleted data for 14 days on the server and 30 days off the server (R15).
- [TO FILL: the periods the owner and counsel confirm for L1, L2, L4 to L9]

## 4. What the driver is told and agrees to

1. **Before tracking starts**, the first time the driver signs in, the app shows *"Set up location once"*: on iPhone, "Allow precise
   location and Always access for background iOS trip tracking…"; on Android, "Allow precise location now so Nuqati can detect trips.
   For automatic tracking when the app is closed, Android may require a one-time Allow all the time selection…", with *Later* and
   *Continue*. *Continue* opens the operating system's own location, notification (and on Android battery) prompts
   (`driver_app/main.dart`, `requestTrackingConsentIfNeeded`). The prompt is shown once per phone; *Check tracking permissions* in
   Settings shows it again.
2. The operating system's prompts show the usage texts written into the app (iOS: `NSLocationAlwaysAndWhenInUseUsageDescription` and
   related keys, set by `ops/ios/prepare_ios_project.py`).
3. In the app, *Settings* has three short pages in Arabic, English and Urdu: *Usage policy* (how points are counted), *Data policy*
   (what is kept, who sees it) and *Privacy policy* (the company decides why, Privacy Mode, permissions, how to ask for a copy or
   deletion) (`driver_app/nuqati_adaptive.dart`, `NuqatiPolicyKind`).
4. The public privacy policy at `/privacy-policy/` (Arabic and English), section 3 "Background location and why it is needed".
5. **Gaps:** the app does not record on the server that the driver saw item 1 or accepted anything (the "driving policy"
   acknowledgement records only that the phone received the company's thresholds, `features/driving_policy.py`). Neither app links the
   public privacy policy. The *Set up location once* text does not say who sees the data or that positions on request (L4) exist.
   [TO FILL: the legal basis per customer (consent, contract, legitimate interest or another PDPL basis); if it is consent, how it is
   recorded and how it can be withdrawn]

## 5. The driver's controls

- **Privacy Mode**: the driver asks, the company approves, and location is not collected while it is active; it cannot start during a
  trip; every change is audited without coordinates (`docs/ARCHITECTURE.md` section 7, Privacy Audit page).
- **Passenger trip**: the driver can mark a trip made as a passenger; it then counts for no score or report (`backend/app/passenger_trips.py`).
- **Permissions**: the driver can withdraw location permission in the phone's settings; trips are then not recorded.
- **Sign out**: the driver can sign out in the app. [TO FILL: confirm on a phone that a signed-out app records and sends nothing; not verified for this draft]
- **Access, copy, correction, deletion**: through the company, as in [DATA_SUBJECT_REQUESTS.md](DATA_SUBJECT_REQUESTS.md). The driver
  app has no "download my data"; dashboard users have it in *My account*.

## 6. Necessity and proportionality

| Question | Answer from the product | To confirm |
|---|---|---|
| Purpose | Trip records, driving-safety events and scores, vehicle use and maintenance, geofences, help in an emergency | [TO FILL: each customer's stated purpose] |
| Is precise location needed? | Speed and harsh-event detection, distance, road limits and geofences need precise GPS during trips | — |
| Is background location needed? | Trips start and end by themselves and are recorded with the screen locked; a driver does not handle the phone while driving | — |
| Outside working time? | Location is uploaded only during trips (L1, L2) and on explicit events (L4 to L7); Privacy Mode covers off-duty time after approval | [TO FILL: does any customer need tracking outside working hours? If not, should Privacy Mode be on by default outside shifts?] |
| Position on request (L4) | Lets a manager find a vehicle between trips | [TO FILL: keep, show the driver a notice when a position is sent, or limit it to trips] |
| Minimisation already in place | Accuracy filter (worse than 50 m refused), no positions in heartbeats or the audit trail, the app kind only for phone use, positions on SOS and assistance only when pressed | — |

## 7. Risks and measures

Likelihood and severity are for the owner and counsel to rate (low, medium, high).

| Risk to the driver | Measures in the product | Still open | Likelihood / severity |
|---|---|---|---|
| Monitoring beyond work (home, private trips, off-duty) | Privacy Mode; passenger trips; uploads only during trips and on explicit events | Privacy Mode needs manager approval each time; L4 works between trips without a notice to the driver | [TO FILL] |
| Positions kept longer than needed | Retention schedule (proposal); GPS clean-up, off by default (pending pull request) | No period confirmed; events keep places (R2); backups | [TO FILL] |
| Unfair decisions from wrong data (GPS error, wrong road limit, wrongly detected phone use) | Accuracy and GPS-quality gates per event (Configuration), road-speed *Trial* mode and manager review ("correct" / "wrong"), passenger-trip marking, terms say results are estimates | No formal right for the driver to contest an event in the app | [TO FILL] |
| Access by the wrong person (another company, a former manager, a stolen account) | Company isolation tests, roles and custom roles, two-step sign-in for chosen roles, deactivation ends every session, security audit | Two-step sign-in is optional; scheduled reports may go to any address (finding S6) | [TO FILL] |
| Breach of the server or a backup | Encrypted transport, hashed passwords, encrypted off-server backups, incident runbook ([INCIDENT_RESPONSE.md](INCIDENT_RESPONSE.md)) | Contacts in the runbook to fill; hosting country and contract | [TO FILL] |
| Transfer outside the Kingdom | — | Hosting, SMTP, MapTiler, Google Fonts, Google Drive backup copy ([DATA_INVENTORY.md](DATA_INVENTORY.md) section 4) | [TO FILL] |
| Driver not properly informed | Set-up dialog, operating-system prompts, in-app policy pages, public privacy policy | No record of notice or consent; apps do not link the public policy; set-up text silent on L4 and on who sees the data | [TO FILL] |
| Safety (distraction) | Alerts are sounds and lock-screen notices; the app tells drivers not to handle the phone while driving | — | [TO FILL] |

## 8. Decision and sign-off

| | |
|---|---|
| Residual risk after the measures | [TO FILL: acceptable / acceptable with the actions below / not acceptable] |
| Actions agreed, owner and date | [TO FILL] |
| Does SDAIA need to be consulted? | [TO FILL: counsel] |
| Approved by (owner) | [TO FILL: name, date] |
| Reviewed by (counsel) | [TO FILL: name, date] |
| Next review | [TO FILL: date, at most 12 months later] |
