# Architecture

Describes the code as it stood after Phase 0 and the backend split of Phase 1 (November 2026). Everything here was read
from the source; numbers are what the code does, not what it intends. Sources are named so a
reviewer can check them.

## 1. Components

| Component | Technology | Code | How it runs |
|---|---|---|---|
| API | Python 3.12, FastAPI, SQLAlchemy 2, Pydantic 2 | `backend/app/` (about 140 endpoints in `features/*.py`, assembled by `main.py` (section 1a); routers in `whatsapp.py`, `hardware.py`, `vehicle_handover.py`; report code in `concept_reports.py`, `report_subscriptions.py`) | `api` service, `uvicorn app.main:app` on port 8000, behind Caddy |
| Web dashboard | React 19, TypeScript (strict), Vite, Leaflet | `web/src/` (`App.tsx` is the whole shell) | Built into static files and served by Caddy (`web` service) |
| Reverse proxy | Caddy 2 | `web/Caddyfile` | Serves the SPA, proxies `/api/*` to `api:8000`, sets security headers |
| Driver app | Flutter, Kotlin (Android) and Swift (iOS) tracking | `driver_app/` | Built by GitHub Actions; local SQLite queue; talks to the API over HTTPS |
| Manager app | Flutter, `flutter_map` | `manager_app/` | Built by GitHub Actions; same login as the dashboard |
| Tracker receiver | asyncio TCP servers: Teltonika Codec 8 / 8E (5027), Ruptela records (5028), Meitrack AAA reports (5029) | `backend/app/teltonika_receiver.py`, `tracker_protocols.py`, `tracker_params.py`, `hardware.py` | `teltonika` service, ports 5027 to 5029, bound to `127.0.0.1` unless configured |
| Report scheduler | Python loop | `backend/app/report_subscriptions.py` | `report_scheduler` service; checks for due email reports every 30 seconds |
| Database | PostgreSQL 16 | models in `backend/app/models.py`; schema changes are Alembic revisions in `backend/app/migrations/` (older tables are still created by SQL executed at import time) | `db` service with a named volume |
| Database backup | POSIX shell on `postgres:16-alpine` | `ops/backup/` (`backup.sh`, `offsite.sh`, `restore_drill.sh`) | `db_backup` service: daily dump into the `nuqati_backups` volume, health goes red when the last good dump is older than 26 hours (see [docs/OPERATIONS.md](OPERATIONS.md)) |

## 1a. Backend module map

`backend/app/main.py` is only an assembly file. The code that used to be in it now lives in
`api_app.py` and `features/`. **The order of the imports in `main.py` is the order in which routes
are registered.** FastAPI uses the first route that matches a path, so do not reorder the imports
without a reason; `test_repo_hygiene.py` fails if `main.py` gains code or a route module is not
imported.

| Module | Contains |
|---|---|
| `api_app.py` | the `app` object, CORS, base tables and vehicle schema DDL; everything else imports `app` from here. API docs (`/docs`, `/redoc`, `/openapi.json`) are off unless `NUQATI_ENABLE_API_DOCS` is set |
| `audit.py` | the security audit trail: creates the `security_audit` table at import and offers `audit()` / `audit_commit()`; feature modules import it, it never imports them |
| `features/security_audit_log.py` | `GET /api/v1/security-audit`: reads the audit trail (super admin: all companies; company admin: own company) |
| `features/mobile_audit.py` | driver-app evidence and audit trails: privacy requests, lifecycle, heartbeats, notifications |
| `features/health.py` | `/health` (liveness) and `/ready` (checks the database) |
| `features/auth_accounts.py` | login, logout, password reset, e-mail change, driver login |
| `features/directory.py` | create and list users, companies, drivers, vehicles, odometer readings |
| `features/maintenance.py` | maintenance schedules, vehicle care, tyre schedules, smart-oil estimate |
| `features/admin_records.py` | edit and delete records; company logo on edit |
| `features/driver_accounts.py` | driver accounts, `/mobile/me`, company logo and branding for the driver |
| `features/fleet_settings.py`, `geofence_zones.py` | thresholds and severity settings; geofence zones and geometry |
| `features/scoring.py` | Safety Score v1, score policy, flexible RAG, phase 4 risk |
| `features/driving_policy.py` | geofence crossings, mobile driving policy and acknowledgements, event conditions |
| `features/trips.py` | trip lifecycle and ingestion: start, GPS samples, safety events, finish, force-end |
| `features/invitations.py`, `branding.py`, `monthly_reports.py`, `assistance.py`, `fleet_overview.py` | user invitations; branding and labels; monthly reports and export; roadside assistance; fleet overview |
| `features/live_tracking.py`, `diagnostics.py`, `connection_alerts.py` | live snapshot and shares; driver-app diagnostics; unreachable-driver alerts |
| `features/shared.py` | small helpers used by several features (`own_driver`, company logo setting) |

Routers that were already separate (`whatsapp.py`, `hardware.py`, `vehicle_handover.py`,
`concept_reports.py`, `report_subscriptions.py`, `connectivity_alerts.py`) are attached from `main.py`
after the feature modules, as before. A feature module starts with `from ..api_app import app` and
must never import `main.py` (it would be circular). **Relative imports inside functions are one level
deeper than they were in the old `main.py`:** write `from ..db import SessionLocal`, not
`from .db import ...`; a wrong one only fails when the function runs (for the startup hook, at
startup). `test_repo_hygiene.py` resolves every relative import, including those inside functions. Tests that check code text use
`backend/backend_source.py`, which reads all of these files as one text.

## 2. Request path and the main data flow

```mermaid
sequenceDiagram
  participant App as Driver app
  participant API as FastAPI
  participant DB as PostgreSQL
  App->>App: detect a trip and store GPS points and events in local SQLite
  App->>API: POST /api/v1/mobile/trips/start with client_trip_id
  API->>DB: map client_trip_id to a trip (idempotent, resumes if known)
  loop every GPS sample, oldest first
    App->>API: POST /api/v1/mobile/trips/{id}/sample with sample_id
    API->>DB: drop duplicates and poor fixes, add distance, derive events
  end
  App->>API: POST /api/v1/mobile/trips/{id}/safety-event with event_id
  App->>API: POST /api/v1/mobile/trips/{id}/finish
```

What the server does with each sample (`submit_sample` in `features/trips.py`):

- Rejects fixes with accuracy worse than 50 m, capture times more than 30 s in the future or
  14 days in the past, and samples older than the newest accepted one (the client must upload
  oldest first).
- Stores a receipt per `(trip_id, sample_id)`, so a retry after a lost response never double
  counts. Samples closer than 0.7 s to the previous one are acknowledged but ignored.
- Adds point-to-point distance only when both fixes have accuracy of 30 m or better and the step is
  between 5 m and `min(80 m/s x elapsed, 1000 m)` and speed-plausible. This filters stationary
  jitter and GPS jumps.
- Detects speeding (company threshold, plus an "excessive" margin), harsh acceleration and
  braking (the speed change over about two seconds of the trip's points; one jump, a crawl below
  15 km/h or a poor fix is not judged: `app/harsh_events.py`, the rule the phones use), harsh
  cornering (heading change over three points with legs of 15 m or more, 18 degrees a second or
  more) and geofence events. A braking or acceleration event sent by a phone is recorded only when
  the trip's points show it.
- Applies per-company GPS-quality conditions (accuracy, fix age, HDOP, satellites). When
  enforcement is on and metadata is missing, the event is **not** recorded (fails closed) but the
  location is still stored.
- Records at most one event per type per trip every 30 seconds.

## 3. Identity and access

- **Roles:** `super_admin`, `workshop_staff`, `company_admin`, `fleet_manager`, `representative`,
  `driver` (`backend/app/auth.py`). Company scoping is enforced on the server (`scope()`), not in the UI.
- **Company isolation:** every role except `super_admin` belongs to one company, and the server limits every list to it. A Super
  Admin belongs to none, so the dashboard states the company it is working in on every request with the `X-Nuqati-Company` header
  (a company id, or `none` while no company is chosen). The server applies it to every list (`auth.py`: `acting_company`, `limited`,
  `tenant`, `chosen_company`): one company's rows for an id, nothing for `none`, every company only when the header is absent
  (scripts and older clients; the dashboard always sends it). The header is ignored for every other role. In the dashboard it is added
  in one place (`web/src/companyScope.ts`, a wrapper around `fetch`), the dashboard starts again from empty when the company changes,
  and company pages are replaced by "Select a company" until one is chosen. Not limited by the header: the list of companies, platform
  accounts in Users, Subscription, and the platform security audit log. A new list endpoint must use these helpers
  (`test_company_isolation_contract.py` counts hand-written Super Admin tests; `test_company_isolation_postgres.py` proves the rule).
- **Dashboard login:** email and password. Passwords use PBKDF2-SHA256 with 600,000 rounds; a
  dummy hash is verified for unknown accounts so timing does not reveal them. The access token
  is an HMAC-SHA256 signed `body.signature` token valid for 8 hours, kept in `sessionStorage`.
- **Driver login:** phone or Iqama number plus password plus an app-install `device_id`. Each
  driver is locked to **one device session** (`driver_device_sessions`); logging in elsewhere
  or a manager's "release" revokes the old one. Driver tokens carry the session id; refresh
  tokens last 30 days.
- **Brute-force protection:** database-backed rate limits on login, reset and email-change
  endpoints (`auth_limits.py`); identifiers are stored only as HMAC digests.
- **Request limits per user:** `rate_limits.py` limits GPS samples, safety events, tracking heartbeats, exports and
  report screens with in-memory token buckets keyed by user id (not IP address, so the proxy chain does not matter).
  Ingestion starts in log-only mode, exports and reports are enforced. Details and sizing: `docs/OPERATIONS.md` section 7.
- **Request admission:** `db.get_db` is asynchronous and lets only as many requests proceed as the database connection pool
  can serve (`db_pool.py`, default 10 of 15 connections). A burst queues in the event loop instead of exhausting the worker
  threads and the pool at the same time, which stalled the API in the load test. Details: `docs/OPERATIONS.md` section 8.
- **Secrets:** `NUQATI_AUTH_SECRET` (at least 32 characters) signs every token. Changing it
  signs everyone out, unless the old value is put in `NUQATI_AUTH_SECRET_PREVIOUS` for the
  rotation window: that value is accepted for verifying only, never for signing
  (`auth.signature_valid`). Runbook: `docs/compliance/SECRET_ROTATION.md`.
- **Two-step sign-in (TOTP, optional, since Phase 4.3):** with `NUQATI_MFA_KEY` set, a dashboard account can add a 6-digit authenticator code to its password;
  roles in `NUQATI_MFA_REQUIRED_ROLES` must. `POST /api/v1/auth/login` then answers `mfa_required` (or `mfa_setup_required`) with a short-lived
  token that `current_user` refuses (type `mfa` / `mfa_setup`), and `POST /api/v1/auth/login/mfa` exchanges it plus a code for the session. The secret is stored
  AES-256-GCM encrypted under `NUQATI_MFA_KEY` (`user_mfa`), a code works once (last time step is stored), wrong codes lock the second step for longer and
  longer, recovery codes are stored as salted PBKDF2 hashes. An enrolled account is never let in with the password alone, also when the key is lost.
  Code: `mfa.py` (algorithm, no database), `mfa_db.py` (storage), `features/mfa_accounts.py` (routes), `mfa_tools.py` (server command).
  Runbook: `docs/OPERATIONS.md` section 9.
- **Logout:** `POST /api/v1/auth/logout` raises the user's `auth_version`, so every token the
  user holds, in every browser, stops working. The web app's **Log out** button calls it
  (best effort) after clearing its own session.
- **Change log:** database triggers write one row to `change_log` for every added, changed or removed row of the 33 tables that hold
  data people enter or decide, with the signed-in account (stated per transaction by `change_log.py`) or the database role. Append-only,
  readable in the dashboard (Administration > Change Log) and through `GET /api/v1/change-log`. Reference: `docs/CHANGE_LOG.md`.
- **Audit trail:** `audit.py` writes one row per security-relevant event to `security_audit`:
  sign-in successes and failures, password and e-mail changes, user, driver, vehicle and company
  changes, device releases, invitations, settings, report exports and scheduled
  reports. Rows hold the actor, company, target, outcome, client IP (authentication events only)
  and a small `detail` object; passwords, tokens and coordinates are filtered out. The insert runs
  in a connection-level savepoint and never raises, so a failure to audit cannot fail a request.
  `test_security_guards.py` lists which handlers must audit.

## 4. Data model

- **ORM models** (`models.py`): companies, drivers (+ metadata), vehicles, trips, odometer
  readings, maintenance schedules, users, driver accounts and device sessions, driving events,
  driver locations, per-company driving settings and event conditions, app settings,
  account invitations.
- **Tables without an ORM model** (created by SQL until Phase 3.2, now part of the baseline revision; the code in `api_app.py`, the
  `features/` modules, `hardware.py`, `report_subscriptions.py` reads and writes them with `text()` SQL): audit and evidence tables (privacy requests and
  audit, lifecycle, notification, tracking heartbeat, safety observations, admin trip actions),
  trip numbering and client-ID / sample / event receipts, driver service history, dashboard
  account tokens, two-step sign-in (`user_mfa`, `user_mfa_recovery_codes`; accessed by `mfa_db.py`), driver announcements (`announcements`, `announcement_recipients`; `features/announcements.py`, rules in `announcement_logic.py`), driver recognition (`recognition_periods`, `recognition_awards`, `recognition_exclusions`, `driver_recognition_prefs`; `features/recognition.py`, rules in `recognition_logic.py`), workshop assistance requests, mobile diagnostics, telematics devices and
  points, report email subscriptions, the security audit trail (`audit.py`) and the auth
  rate-limit table (`auth_limits.py`).
  `vehicle_handover.py` defines its own ORM tables, including photos stored as binary rows.
- **Migrations (Alembic, since Phase 3.3; the only way the schema changes since Phase 3.4).** `backend/app/migrations/` holds
  numbered revisions; `0001` is the baseline, the schema the application used to build by itself, `0002` adds the two-step sign-in tables, `0003` the driver announcements, `0004` the monthly driver recognition, `0005` the vehicle service records (battery and tyre invoices with warranty), `0006` the vehicle class (LV light / HV heavy) and the removal of stored live-share links, `0007` the event values per vehicle class, `0008` the account type (company or individual), `0009` the driver and vehicle photos (`driver_photos`, `vehicle_photos`; `features/photos.py`, rules in `photos_logic.py`). `0010` the subscriptions (`billing_config`, `company_subscriptions`, `billing_invoices`; `features/billing.py`, the rules in `billing_logic.py`, the SQL in `billing_db.py`, and `billing_gate.py`, the one check that refuses changes with 402 for a company that has not paid). `0011` the iPhone notification addresses (`push_devices`; `features/push.py`, the rules in `push_logic.py`: when a message is sent, a background thread asks Apple's push service to tell the phones of the drivers addressed; inert until `NUQATI_APNS_*` is set), `0012` lets the same list hold Android phones (their Firebase tokens; the rules in `fcm_logic.py`, inert until `NUQATI_FCM_*` is set). `python -m app.migrate`
  applies them and adopts an existing database without changing it (`docs/DEVELOPMENT.md` section 6). The `api` container
  runs it before the API starts (`NUQATI_RUN_MIGRATIONS=0` skips it). The application code creates no table, column or index:
  a test fails if it tries, and CI checks that the ORM models match the migrated schema. The SQL uses PostgreSQL features
  (`BIGSERIAL`, `ON CONFLICT`), so SQLite works only for a subset of tests.
- **Settings as JSON:** per-company policies live in `app_settings` under keys such as
  `safety_score_policy:{company_id}` and `flexible_rag_policy:{company_id}`.

## 5. Scoring

- **Safety score v1** (`score_policy`): five event categories with integer weights that must
  total 100 (defaults: acceleration 20, braking 20, cornering 20, speeding 25, excessive
  speeding 15), measured as events per 100 km. Below the minimum distance (20 km by default) the
  API returns `score: null` with `reason: insufficient_distance` (`calculate_safety_score`) instead
  of a number, so a driver with almost no driving is never shown 100.
- **Flexible RAG** is opt-in per company and lower-is-better; it is never converted to the
  100-point scale.
- **Reports:** monthly reports, a report suite (trip movement, daily trips, utilisation, daily
  RAG) with Excel / CSV / PDF export (`concept_reports.py`), and scheduled email reports.
  Fuel and engine-idle fields are intentionally empty because no source exists for them.

## 6. Background work

| Job | Where | Cadence |
|---|---|---|
| Connection monitor (offline drivers, email alerts) | thread inside the API process (`connectivity_alerts.py`) | every 60 s; a driver is overdue after 15 min without a heartbeat; failed emails retry after 5 min |
| Scheduled email reports | `report_scheduler` service | polls every 30 s; one heartbeat per cycle |
| Tracker ingestion | `teltonika` service | continuous TCP; heartbeat every 15 s (`app/heartbeat.py`) |
| Database backup | `db_backup` service | daily at 23:00 UTC; prunes dumps older than 14 days; optional encrypted copy to Google Drive after each dump (`NUQATI_OFFSITE`, prunes after 30 days) |
| Legacy tyre-schedule backfill | API startup hook | once per start |

## 7. Privacy features

- **Privacy Mode:** a driver requests it (tracking continues while the request is pending), an
  admin approves or rejects it in the Privacy Audit screen, and the app switches native tracking
  off only after approval **and** only when no trip is running. Approval reaches the phone while
  the app UI is running or next resumes; there is no background push (see
  `docs/history/PRIVACY_APPROVAL_BOOT_RECOVERY_20261120.md`). Every toggle is written to an
  append-only audit that contains no coordinates.
- **Live-share links:** random token stored only as a hash, with expiry and revocation. The
  public endpoint returns a position only if the trip is active, the fix is under 120 s old with
  accuracy of 100 m or better, and Privacy Mode is off.
- **Retention:** precise GPS points (rule R1) can be deleted after a set number of days by
  `backend/app/gps_retention.py`, run from the API's monitor thread; it is **off** until
  `NUQATI_GPS_RETENTION_DAYS` is set (at least 120). The other rules in
  `docs/compliance/RETENTION_SCHEDULE.md` have no job yet; the data inventory is `docs/compliance/DATA_INVENTORY.md`.

## 8. External services

| Service | Used for | Configuration |
|---|---|---|
| SMTP | Invitations, password reset, alerts, scheduled reports | `NUQATI_SMTP_*`, `NUQATI_EMAIL_FROM` |
| Meta WhatsApp | Webhook verification (`/api/v1/whatsapp/webhook`) | `NUQATI_WHATSAPP_VERIFY_TOKEN`, `NUQATI_WHATSAPP_APP_SECRET` |
| MapTiler | Map tiles in web and Manager app | `VITE_MAPTILER_API_KEY` (build time), `MAPTILER_API_KEY` (Manager) |
| (none) | Leaflet is part of the web build and written into each map frame (`web/src/leafletInline.ts`); no script CDN | the Caddy CSP allows no script host and `connect-src 'self'` |

## 9. Known constraints

These are the reasons the roadmap continues after Phase 0; none is a regression.

1. **Monoliths:** `web/src/App.tsx` (about 1,700 lines, 200+ `useState`) and `driver_app/main.dart`
   (about 2,900 lines), with some lines over 300 characters. The backend `main.py` was split into
   `api_app.py` and `features/*.py` in Phase 1 (section 1a); those modules still hold the old long lines.
2. **Schema by import side effect:** DDL runs when the module loads, in three services, with no
   versioning or rollback.
3. **One HTTP request per GPS sample**, each doing several policy lookups; one Uvicorn process.
4. **Photos in PostgreSQL** (handover inspections): backup size and memory grow with usage.
5. **Custom token format** (rotation works through a single previous-secret window); dashboard token
   in `sessionStorage` while the CSP still allows inline scripts; no second factor for admin roles.
6. **Tracker authentication is IMEI-only**; the network allow-list or a private APN / VPN is the
   real protection.
7. **Data retention:** only GPS points have a clean-up job (`backend/app/gps_retention.py`), off until
   `NUQATI_GPS_RETENTION_DAYS` is set; the other retention rules have none yet.
8. **Health check is shallow:** `/api/v1/health` always answers `ok` and does not touch the database.
9. **PDF exports are English-only** (built-in Helvetica); Arabic shaping needs an embedded font.
10. **Flutter projects are generated in CI**, not committed, so the Android package is still
    `com.example.nuqati_driver` and builds depend on patch scripts inside the workflows.
