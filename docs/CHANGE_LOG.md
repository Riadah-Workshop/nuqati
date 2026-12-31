# Change log: what changed in the database, and who changed it

Since December 2026 (migration `0017`). This document is the reference for the change log: what it records, what it leaves out and
why, how to read it, and how to keep it complete when the database grows. `backend/test_change_log_contract.py` keeps the lists below
equal to the code.

## 1. What it is

Every time a row is **added, changed or removed** in a table that holds data people enter or decide, the database writes one row to
the table `change_log`:

| Column | Meaning |
|---|---|
| `changed_at` | When, to the microsecond |
| `table_name`, `row_id` | Which table and which row (its primary key; for a key of several columns, the values joined by commas) |
| `action` | `INSERT` (added), `UPDATE` (changed) or `DELETE` (removed) |
| `company_id` | The company the row belongs to, when it belongs to one |
| `actor_user_id`, `actor_label` | Who: the signed-in account, and its name and role at that moment |
| `db_role` | The database role that ran the statement |
| `changes` | What: for a change, each changed column with its value **before and after**; for an addition or a removal, the row's values |

It is written by a **database trigger**, not by the application code. That is the point: a change is recorded whichever way it is
made, including plain SQL in the API, a background job, a migration, or a person working directly in the database. No endpoint can
forget to log.

It sits next to the **security audit** (`security_audit`, see `docs/ARCHITECTURE.md` section 3), which records events such as sign-ins,
failed sign-ins and exports. The security audit answers "what did this person do"; the change log answers "what happened to this
record, and what was it before".

## 2. Who is recorded

- **A signed-in account** (dashboard user or driver): the API states the account at the start of every database transaction of the
  request (`backend/app/change_log.py`), and the trigger copies it. The statement is transaction-local, so it can never carry over to
  another person's request on a shared connection.
- **Nobody signed in** (a background job, a migration, a person in `psql`): `actor_user_id` is empty and `db_role` (`session_user`)
  says which database role did it. The dashboard shows this as "System or direct database access".
- The phone's high-volume uploads (GPS samples, heartbeats, safety events, diagnostics) do not state the account. They only write
  tables that are not recorded (section 4), and the extra statement would be paid thousands of times a minute for nothing.

## 3. What is recorded

54 tables:

- **Accounts and companies:** `companies`, `users`, `account_invitations`, `company_subscriptions`, `billing_config`, `billing_invoices`
- **Drivers:** `drivers`, `driver_metadata`, `driver_accounts`, `driver_photos`, `driver_privacy_requests`, `driver_recognition_prefs`,
  `driver_service_history`
- **Vehicles and maintenance:** `vehicles`, `vehicle_photos`, `maintenance_schedules`, `odometer_readings`, `vehicle_service_records`,
  `vehicle_service_attachments`, `telematics_devices`, `vehicle_status_events` (each change of a vehicle's status, and each trip driven
  in a vehicle that was not Active; the status itself is on `vehicles`)
- **Shared location links:** `location_shares` (a link that shows one vehicle's live location to anyone who has it; only the hash of
  its secret is kept)
- **Vehicle handover:** `handover_assignments`, `handover_inspections`, `handover_photos`
- **Settings:** `app_settings` (branding, safety and scoring policies, geofences), `company_driving_settings`,
  `company_class_thresholds`, `company_event_conditions`, `report_email_subscriptions`
- **Messages and recognition:** `announcements`, `recognition_periods`, `recognition_awards`, `recognition_exclusions`
- **Challenges:** `recognition_challenges` (a contest a manager sets), `recognition_challenge_results` (its frozen result)
- **App error reports:** `app_error_reports` (an error an app reported, and that support resolved it; a platform row: it belongs to no
  company's records and only a Super Admin sees it)
- **Workshop:** `workshop_assistance_requests`
- **Workshop tickets:** `workshop_ticket_events` (the timeline of a workshop request)
- **Service programs:** `service_programs`, `service_program_items` (a reminder itself is a row of `maintenance_schedules`)
- **Event rules:** `vehicle_groups` (a group of vehicles), `event_rule_overrides` (the event values and switches of one group or one
  vehicle; which group a vehicle is in is on `vehicles`)
- **Custom roles:** `company_roles` (a role's name and its level for each page; who holds a role is on `users`)
- **Documents and cleaning:** `fleet_documents` (a vehicle's inspection, insurance and registration; a driver's licence and Iqama:
  the expiry day and that a photo was added, never the photo), `document_admin_reminders` (the day a company's managers were
  e-mailed their document reminders), `in_vehicle_alerts` (buzzer and voice settings per event), `truck_ban_rules`, `truck_ban_opt_outs`, `truck_ban_violations` (truck ban times and entries during a ban), `truck_ban_updates` (reminders and proposals from Muroor announcements), `company_class_switches` (a vehicle class's own event switches), `company_sites` (0042 only: removed by 0043, a driver has a city instead), `vehicle_cleaning`, `vehicle_cleaning_photos`
- **Journey management:** `journeys` (a planned journey: who drives which vehicle where and when, its risk and its state),
  `journey_approvals` (each approval or rejection of a journey, with who decided)
- **Passenger accounts:** `passenger_attendance` (each boarding: check-in, check-out, arrived safely), `sos_alerts` (raised, acknowledged);
  the places are hidden as every coordinate is

Details:

- A change lists **only the columns that changed**. Saving a form without changing anything records nothing.
- A change that only moves a row's own bookkeeping (`updated_at`, the sign-out counter `auth_version` of an account, or what the
  tracker receiver moves on a device with every batch of records: `last_seen_at`, `trip_cursor_at`, `panic_on`) records
  nothing; signing out is in the security audit.
- In `app_settings`, machine counters are skipped: keys starting with `live_request:`, `last_live_fix:`, `gps_event_ops:`,
  `driver_login_ack:`, `driving_policy_ack:`, `live_share:` and `live_active_event_kinds:`. A company's own settings (for example
  `driving_event_policy:12`) are filed under that company.

## 4. What is not recorded

36 tables, in four groups:

- **Machine data from phones and trackers.** Many rows a minute, written once and never edited by a person; logging them would double
  the largest tables for no answer to "who changed it": `driver_locations`, `telematics_points`, `trips`, `vehicle_trips`, `driving_events`,
  `geofence_visits`, `driver_connection_alerts`, `mobile_gps_sample_receipts`, `mobile_safety_event_receipts`,
  `mobile_safety_observation`, `mobile_tracking_heartbeat`, `mobile_trip_client_ids`, `mobile_trip_numbers`,
  `deleted_mobile_trip_clients`, `mobile_diagnostics`, `push_devices`, `announcement_recipients`, and the dashcam's
  `vehicle_videos` and `live_video_sessions` (who asked for, watched or deleted a video is in `security_audit`).
  When an administrator ends or deletes a trip, that is recorded in `admin_trip_end_audit` and `admin_trip_deletion_audit`.
- **The audit trails themselves:** `change_log`, `security_audit`, `admin_trip_deletion_audit`, `admin_trip_end_audit`,
  `company_delete_audit`, `handover_audit`, `mobile_lifecycle_audit`, `mobile_notification_audit`, `mobile_privacy_audit`.
- **Sign-in secrets and one-time tokens.** Their content must not be copied anywhere, and the events (password reset, two-step
  sign-in switched on or off, a device released) are in the security audit: `auth_attempt_buckets`, `dashboard_account_tokens`,
  `driver_device_sessions`, `user_mfa`, `user_mfa_recovery_codes`.
- **Road data and road speed results** (revision `0028`). The road map is loaded in full by a machine each month and the results are
  worked out by the server from trips; a manager's review of a result is in the security audit: `road_segments`,
  `road_speed_trips`, `road_speed_findings`.

The list lives in the database function `nuqati_change_log_excluded()` (migration `0017`, made longer by `0028`).

## 5. What is hidden

The log says that these changed, but never copies their content:

- Any column whose name contains `password`, `secret`, `token`, `hash`, `recovery`, `otp`, `latitude` or `longitude`, or is named
  `lat`, `lng` or `lon`: the value is stored as `[hidden]`.
- Any text longer than 2,000 characters (photos, logos, long documents) and any structured value longer than 4,000: stored as its
  length, for example `[3000 characters]`.

Everything else is copied as it is, which includes personal data such as names, phone numbers and ID numbers. Treat the log like the
tables it describes (sections 6 and 8).

## 6. Reading it

- **Dashboard:** Administration > **Change Log**. Filters: what (the kind of record), the kind of change, dates and a search box
  (searches the person, the record number and the values). Each line opens to show every field before and after.
- **Who may read:** a company admin sees the changes of their own company. A Super Admin sees the company they are working in (the
  company selected in the top bar, sent as `X-Nuqati-Company`) plus the changes that belong to no company (platform settings and
  platform accounts). Other roles cannot open it.
- **API:** `GET /api/v1/change-log` with `table`, `row_id`, `action`, `actor_user_id`, `since`, `until`, `search`, `limit` (1 to 500)
  and `offset`; newest first. `GET /api/v1/change-log/tables` lists the recorded tables.
- **SQL**, for an investigation on the server:

  ```sql
  -- the history of one vehicle
  SELECT changed_at, action, actor_label, db_role, changes FROM change_log
  WHERE table_name = 'vehicles' AND row_id = '42' ORDER BY id;

  -- everything one account changed last week
  SELECT changed_at, table_name, row_id, action, changes FROM change_log
  WHERE actor_user_id = 7 AND changed_at >= now() - interval '7 days' ORDER BY id;

  -- changes made outside the application
  SELECT changed_at, db_role, table_name, row_id, action FROM change_log
  WHERE actor_user_id IS NULL ORDER BY id DESC LIMIT 100;
  ```

## 7. It cannot be edited

A second trigger refuses every `UPDATE`, `DELETE` and `TRUNCATE` on `change_log` ("change_log is append-only"). The API has no
endpoint that writes to it. A database superuser can still remove a trigger; that is true of any database and is why access to the
database server itself is restricted (`docs/OPERATIONS.md`).

Two procedures are allowed to remove rows, each by saying so for its own transaction:

- **Retention** (section 8): `SET LOCAL nuqati.change_log_prune = 'on'` allows `DELETE`.
- **Permanent deletion of a company** (`POST /api/v1/companies/{id}/permanent-delete`): removes that company's rows from the log and
  keeps the deletion itself out of it (`nuqati.change_log_off`), so nothing of the company survives in the log of its own deletion.
  The deletion stays on record in `company_delete_audit` and the security audit.

## 8. How long it is kept

Nothing deletes log rows automatically yet. The proposal in `docs/compliance/RETENTION_SCHEDULE.md` (R19) is **24 months**, the same
as the security audit. Until the clean-up job exists, an administrator can prune by hand:

```sql
BEGIN;
SET LOCAL nuqati.change_log_prune = 'on';
DELETE FROM change_log WHERE changed_at < now() - interval '24 months';
COMMIT;
```

Size (an estimate, not measured): a row is a few hundred bytes, so a few hundred changes a day add tens of megabytes a year.

## 9. Adding a table

Nothing to do for a table that should be recorded: `python -m app.migrate` runs `nuqati_change_log_attach()` after every upgrade, and
that function puts the trigger on every table that does not have it and is not excluded. The migration run prints
"Change log: now also recording ...".

For a table that should **not** be recorded (machine data, secrets), the migration that creates it must also replace
`nuqati_change_log_excluded()` with the longer list, and section 4 must name the table with its reason. Two tests fail otherwise:
`test_change_log_contract.py` (a table that is neither listed here as recorded nor excluded) and `test_change_log_postgres.py` (a
table in the real database that is neither).

Give the dashboard words for a new recorded table in `web/src/changeLogUi.ts` (`TABLES`); the contract test checks that too.

## 10. Limits

- It starts on the day migration `0017` is applied. Earlier changes are not in it.
- It records what changed in a row, not why. The reason a person gives (for example an odometer correction reason) is in the row
  itself or in the security audit.
- "Who" is the account that was signed in. If two people share one account, the log cannot tell them apart.
- A failure to write the log never blocks or undoes the change it describes: the trigger turns its own error into a database
  warning. Such a change would be missing from the log; the warning is in the PostgreSQL log.
- PostgreSQL only. The SQLite databases used by unit tests have no triggers and no log.
