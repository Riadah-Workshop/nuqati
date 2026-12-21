# Retention schedule — PROPOSAL

> **Status: proposal. Nothing in this file is in force and no data is deleted automatically today.** The periods are suggested starting points for the owner and legal counsel to change. After they are confirmed, a clean-up job (section 3) will be built to enforce them.
>
> **R1 (GPS points) has its job:** `backend/app/gps_retention.py`, **off** until the server setting `NUQATI_GPS_RETENTION_DAYS` is set (section 3a). The other rules have no job yet.

Why this matters: the privacy policy promises that data is kept only as long as needed, and PDPL expects a retention and minimisation policy (per public legal summaries). Today GPS history, diagnostics and audit rows are kept indefinitely (GPS history until `NUQATI_GPS_RETENTION_DAYS` is set).

## 1. Proposed periods

Key: **Ref** = the table names that hold the data (see [DATA_INVENTORY.md](DATA_INVENTORY.md)). "Then" is what the clean-up job would do.

| # | Data | Ref | Proposed period | Why this period | Then |
|---|---|---|---|---|---|
| R1 | Precise GPS points | `driver_locations`, `telematics_points`, `mobile_gps_sample_receipts` | **12 months** after capture | Enough for a year of disputes and seasonal comparison; the most sensitive data in the system | Delete rows |
| R2 | Trip summaries and driving events | `trips`, `driving_events`, `mobile_safety_observation`, `mobile_safety_event_receipts`, `mobile_trip_*` | **24 months** after the trip | Scores, reports and disputes | Delete rows (events carry coordinates, so they follow the longer period only as a compromise: confirm, or strip coordinates after 12 months) |
| R3 | App health and diagnostics | `mobile_tracking_heartbeat`, `mobile_diagnostics`, `mobile_lifecycle_audit`, `mobile_notification_audit`, `driver_connection_alerts` | **90 days** | Only useful for support and connectivity alerts | Delete rows |
| R4 | Privacy Mode requests and audit | `driver_privacy_requests`, `mobile_privacy_audit` | **24 months** | Proof that a driver's choice was honoured | Delete rows |
| R5 | Vehicle handover evidence | `handover_assignments`, `handover_inspections`, `handover_photos`, `handover_audit` | **24 months after the vehicle is returned** | Damage disputes; photos are large | Delete rows and photos |
| R6 | Security audit trail | `security_audit` | **24 months** | Investigations and accountability; short enough to limit stored IP addresses | Delete rows |
| R7 | Other audit records | `company_delete_audit`, `admin_trip_end_audit`, `admin_trip_deletion_audit` | **5 years** | Evidence of administrative deletions; contain no coordinates | Keep (no action) unless counsel advises otherwise |
| R8 | One-time tokens | `dashboard_account_tokens`, `account_invitations` | **30 days** after use or expiry | No value once used | Delete rows |
| R9 | Sign-in throttle counters | `auth_attempt_buckets` | **7 days** | Only needed while a block is active | Delete rows |
| R10 | Live-share links (feature removed) | `app_settings` rows with key `live_share:*` | Deleted by migration `0006` | Sharing a vehicle position by link no longer exists; the old links were already dead after at most 60 minutes | Migration `0006` deletes rows |
| R11 | Scheduled-report subscriptions | `report_email_subscriptions` | Until disabled or deleted by the customer; review yearly | Operational setting that contains an e-mail address | Customer-controlled |
| R12 | Drivers who left | `drivers`, `driver_metadata`, `driver_accounts`, `driver_device_sessions`, `users` (driver role) | Identifiers (name, phone, ID number) removed **12 months** after the driver is deactivated, unless a legal hold applies | Keeps history usable for a year, then removes identity | Replace name/phone/ID with a neutral label and delete the login; keep aggregated trip records |
| R13 | Dashboard users who left | `users` | Deactivate immediately; delete or anonymise **12 months** later | Audit rows keep the actor id | Anonymise the e-mail and name |
| R14 | Customer company ended | all rows of the company | Existing procedure: permanent deletion needs a verified off-server backup reference (`POST /api/v1/companies/{id}/permanent-delete`) | Already implemented | Follow the procedure |
| R15 | Database backups | on-server dumps (`db_backup`, volume `nuqati_backups`) and off-server copies | **14 days** on the server (automatic, `NUQATI_BACKUP_KEEP_DAYS`); **30 days** off the server (automatic once switched on, `NUQATI_OFFSITE_KEEP_DAYS`; Google Drive keeps deleted copies in its trash for up to 30 more days) (see [BACKUP_RESTORE.md](BACKUP_RESTORE.md)) | Limits how long deleted data can still be restored | Delete oldest dumps (automatic on the server) |
| R16 | Two-step sign-in data | `user_mfa`, `user_mfa_recovery_codes` | While the account exists; removed with the account (database cascade), when the person switches it off, or on a reset | Already implemented | None |
| R17 | Driver messages | `announcements`, `announcement_recipients` | **12 months** after sending (proposed) | A message and who opened it are only useful for a short while; read receipts are personal data about each driver | Delete rows |
| R18 | Driver recognition | `recognition_periods`, `recognition_awards`, `recognition_exclusions`, `driver_recognition_prefs` | Results and certificate numbers: **while the driver is employed plus 12 months** (follows R12); exclusion reasons: **12 months** after the month (proposed) | A certificate must stay verifiable for as long as the driver may show it; exclusion reasons are internal notes about a person | Delete rows with the driver (database cascade); delete exclusion rows |
| R19 | Change log (what changed and who changed it) | `change_log` | **24 months** (proposed) | The same reasoning as the security audit (R6); it copies names and phone numbers from the rows it describes | Delete rows (`SET LOCAL nuqati.change_log_prune = 'on'`, see [../CHANGE_LOG.md](../CHANGE_LOG.md) section 8) |
| R19 | Vehicle service records and invoices | `vehicle_service_records`, `vehicle_service_attachments` | **While the vehicle is in the company's fleet plus 24 months** (proposed; longer if your accountant requires it for invoices) | An invoice and a warranty card are the proof for a warranty claim, a resale and the accounts; the only personal link is the driver or manager who recorded the service | Deleted with the vehicle or the company (database cascade); the API refuses to delete a vehicle that has records; a clean-up job is not built yet |

**Backups and deletion.** Rows deleted by the job can still exist in a backup until that backup expires (R15). State this in answers to deletion requests ([DATA_SUBJECT_REQUESTS.md](DATA_SUBJECT_REQUESTS.md)).

**Legal hold.** If a dispute, claim or investigation concerns a driver, vehicle or company, the job must skip those rows until the hold is lifted. The owner records holds in a short register (who, what, why, date); the job reads it. Until the job exists, do not delete anything by hand that is under a hold.

## 2. Decisions needed

| Question | Options | Proposed |
|---|---|---|
| Are 12 months for GPS points right for your customers' contracts? | 6 / 12 / 24 months | 12 |
| Keep event coordinates beyond 12 months? | Keep 24 months / strip the coordinates at 12 months and keep the event | Strip at 12 months (needs a small change in the job) |
| Is 24 months right for the audit trail and Privacy Mode records? | 12 / 24 / 36 months | 24 |
| How long should driver messages and who opened them be kept? | 6 / 12 / 24 months | 12 |
| How long should the reason a manager removed a driver from a month's ranking be kept? | 6 / 12 / 24 months | 12 |
| How long should vehicle invoices, warranty cards and service records be kept? | While in the fleet + 12 / 24 / 60 months | While in the fleet + 24 months, or longer if your accountant requires it (confirm with them) |
| Should the honour roll show names by default (a driver can hide theirs), or only after the driver agrees? | Show with opt-out / show only with opt-in | Show with opt-out; ask your legal adviser whether opt-in is required for your customers |
| Can a customer company choose shorter periods for its own data? | No / yes, never longer than the maximum | Yes, never longer |
| Who approves a legal hold? | Owner / counsel | Owner, on counsel's advice |

## 3. What the clean-up job will do (to be built after approval)

- Runs daily at a quiet hour as a separate container, like the report scheduler (`python -m app.<module>`), so an error cannot affect the API.
- **Dry run first:** a mode that only counts what it would delete per rule and writes the counts to the log. The first production run is always a dry run that the owner reviews.
- Deletes in **small batches** (for example 5,000 rows) with a pause between them, so the database stays responsive.
- Writes one `security_audit` row per rule per run: rule id, rows deleted, cut-off date. No personal data in that row.
- Reads its periods from one configuration place (environment or a settings table) so a change needs no code release, and refuses periods shorter than a safe minimum to protect against typing mistakes.
- Skips anything under legal hold (section 1).
- After large deletions, a manual `VACUUM` (or autovacuum catching up) is needed to return space; the runbook will say when.
- Photos (R5) live in PostgreSQL, so deleting them is also what keeps backup size under control.

## 3b. Dashcam video: 15 days, built and always on

Decided by the owner on 21 December 2026. `backend/app/dashcam_videos.py` (`housekeeping`, about every hour from the API's monitor thread):

- A stored video (`vehicle_videos`, and its file on the `nuqati_videos` volume) is deleted **15 days after it arrived**. The row and the file both go. Each run that deleted something writes one `security_audit` row (`retention.video_purge`: how many, never which vehicle).
- A request no camera answered within a day is marked failed, and a failed request leaves the list 15 days after it was made.
- The live picture is not kept at all: its file is deleted when the viewing ends. `live_video_sessions` (who watched which camera, when) stays as a viewing record and follows R6.
- A manager can delete a video earlier from the Video Gallery (`video.delete` in the audit).
- Not done yet: a legal hold. A video needed for a dispute or an insurance claim must be downloaded from the gallery before its 15 days are over.
- Videos are files, so they are **not in the database backups** (BACKUP_RESTORE.md). Losing the volume loses at most the last 15 days of video.

## 3a. The GPS clean-up (R1), built and off by default

`backend/app/gps_retention.py` (rules in `backend/app/gps_retention_logic.py`) does section 3 for R1:

- **Off** while `NUQATI_GPS_RETENTION_DAYS` is empty or `0` (the default in `compose.yml`). A deploy never deletes anything by itself.
- Set it to a number of days, **at least 120** (the driver app may still upload a trip recorded offline up to 90 days after it was driven, so a shorter period could delete points that are still arriving) and at most 3650. A value it cannot trust (not a whole number, negative, too short, too long) deletes nothing and writes `NUQATI_GPS_RETENTION_REFUSED` to the API log. The proposal above is **365**.
- Runs about every six hours from the API's monitor thread. Deletes the GPS points (`driver_locations`) and the duplicate-guard receipts (`mobile_gps_sample_receipts`) of trips that **ended** more than that many days ago, a whole trip at a time; a trip still active is never touched. Deletes tracker points (`telematics_points`) recorded more than that many days ago, and clears the start and end positions kept on vehicle trips (`vehicle_trips`) that ended longer ago; the trip rows themselves stay, as phone trips do. Batches of 50 trips (5,000 tracker points) with a pause between them, at most 200 batches per run; a large first backlog is finished over several runs.
- Keeps the trip rows (times, distance, driver, vehicle), driving events (R2, still to be decided), odometer readings and everything else. A route on the map, speeding duration in a score, "who was here" and other reads of points have nothing left for trips older than the period.
- **Dry run:** `NUQATI_GPS_RETENTION_DRY_RUN=1` counts what would go and deletes nothing. Every run that finds something writes the line `NUQATI_GPS_RETENTION` to the API log and one `security_audit` row (`retention.gps_purge`, target `R1`: days, cut-off date, counts; never a place).
- Not done yet: a legal-hold register (section 1) and per-company periods. Until there is one, do not switch it on while a dispute needs old routes, or take a backup of the database first and keep it.

**Switching it on:** take a backup ([BACKUP_RESTORE.md](BACKUP_RESTORE.md)); in Coolify, `api` service, set `NUQATI_GPS_RETENTION_DAYS=365` and `NUQATI_GPS_RETENTION_DRY_RUN=1`, redeploy, and read the counts in the log or the security audit; then remove the dry-run line and redeploy. After the first large deletion, run `VACUUM (ANALYZE) driver_locations;` in a quiet hour to give the space back to PostgreSQL.

## 4. Open items

1. Owner and counsel confirm or change section 1.
2. Decide the questions in section 2.
3. Approve building the job (a Phase 2.2 task) and the legal-hold register. (The R1 GPS job exists, off by default: section 3a.)
4. Align the public privacy policy wording ("retention varies by record category") with the confirmed periods, and add the periods to the customer contract or data-processing terms.
