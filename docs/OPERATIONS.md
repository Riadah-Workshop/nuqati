# Operations guide

How to tell that Nuqati is healthy, what to check and when, and what to do when something is not. Written for the person who runs the Coolify server. For security incidents use [compliance/INCIDENT_RESPONSE.md](compliance/INCIDENT_RESPONSE.md); for data recovery use [compliance/BACKUP_RESTORE.md](compliance/BACKUP_RESTORE.md).

## 1. The services

| Service (`compose.yml`) | What it does | Restarted if it crashes | Has a healthcheck |
|---|---|---|---|
| `web` | Serves the dashboard, forwards `/api/*` to the API | yes | no |
| `api` | The application. It applies pending database migrations before it starts and refuses to start if one fails (`NUQATI_RUN_MIGRATIONS=0` skips this) | yes | **yes**: `GET /api/v1/ready` (needs the database) |
| `db` | PostgreSQL 16 | yes | **yes**: `pg_isready` |
| `db_backup` | One database dump a day into the `nuqati_backups` volume; when switched on (`NUQATI_OFFSITE`), an encrypted copy to Google Drive after each dump | yes | **yes**: red when the last good dump is older than 26 hours, or (copy switched on) the last good off-server copy is older than 50 hours or its settings are wrong |
| `teltonika` | Receives positions from tracker hardware (Teltonika on port 5027, Ruptela on 5028, Meitrack on 5029) | yes | **yes**: its event loop writes a heartbeat every 15 s; unhealthy after 90 s without one |
| `report_scheduler` | Sends scheduled e-mail reports | yes | **yes**: one heartbeat per cycle (about every 30 s); unhealthy after 15 minutes without one |

"Restarted if it crashes" is Docker's `restart: unless-stopped`. It restarts a container that **stopped**; it does **not** restart one that is still running but stuck or marked unhealthy. A red healthcheck is a signal for a person (Coolify shows it), not an automatic repair.

**Worker heartbeats (since Phase 3.2).** `teltonika` and `report_scheduler` write a small file (`/tmp/nuqati-<name>.alive`) from the code that must keep running; the healthcheck runs `python -m app.heartbeat <name> <limit>` and fails when the file is older than the limit. A frozen receiver or a stuck scheduler therefore shows as **unhealthy** in Coolify instead of "running". The check proves the worker's loop is alive; it does not prove that trackers are sending data (a quiet night is normal) or that the database is reachable (that is `/api/v1/ready`). If a worker is unhealthy: `docker logs <container> --tail 100`, then restart that service in Coolify.

**Letting a stuck worker restart itself (optional, off by default).** Set `NUQATI_WORKER_WATCHDOG_SECONDS` in Coolify, for example `600` (minimum 120). A small thread inside each worker then ends the process, with exit code 70 and a `CRITICAL ... ending the process` line in the log, when its heartbeat is that old, and `restart: unless-stopped` starts a fresh one. Leave it off until you have watched the heartbeats for a while; a watchdog set too low would restart a healthy worker. A restarted receiver drops its open tracker connections; the devices reconnect and resend what they had not yet delivered.

## 2. Health signals you can read from outside

| URL | Meaning | Answers |
|---|---|---|
| `https://<your-domain>/api/v1/health` | The API process is up. Does not touch the database | `200 {"status":"ok",...}` |
| `https://<your-domain>/api/v1/ready` | The API **and** the database answer | `200 {"status":"ready"}`, or `503` if the database does not answer (the API gives up connecting after 5 seconds) |

Neither shows any data. **Point an external uptime monitor at `/api/v1/ready`** (any service that checks a URL every 1 to 5 minutes and e-mails or messages you; most have a free tier). Alert on anything other than `200`. This is the one alarm that still works when the whole server is down, which nothing running on the server can tell you.

Also in Coolify: enable its notifications (e-mail, Telegram or similar, where your version offers them) for failed deployments and stopped or unhealthy containers.

## 3. What to check, and when

| When | What | How |
|---|---|---|
| Every working day (1 minute) | Dashboard opens, map shows recent positions | Browser |
| Weekly | All services healthy in Coolify, including `db_backup` | Coolify |
| Weekly | The latest backups exist and are not shrinking | `docker exec <db_backup-container> ls -l /backups`. A `WARNING ... less than half the size` in `docker logs <db_backup-container>` means a dump was much smaller than the one before |
| Weekly | Disk space | `df -h` on the server (see section 4) |
| Weekly | Failed sign-ins and other unusual security events | Dashboard API `GET /api/v1/security-audit?outcome=failed` as a super admin |
| After every merge to `main` | Coolify finished, `/api/v1/ready` answers, you can sign in | |
| Monthly | The latest **Security checks** run (Actions tab): new findings, Dependabot pull requests | GitHub |
| Every 6 months | A **restore drill** and an entry in the drill log | [BACKUP_RESTORE.md](compliance/BACKUP_RESTORE.md) section 4 |

## 4. Disk space: what grows

| What | Where | Growth | Limit |
|---|---|---|---|
| Database | volume of the `db` service | Locations, trips, events and handover photos grow with every vehicle and every day | GPS points: `NUQATI_GPS_RETENTION_DAYS` (off by default, see [compliance/RETENTION_SCHEDULE.md](compliance/RETENTION_SCHEDULE.md) R1); everything else: none yet |
| Backups | volume `nuqati_backups` | About 14 dumps (one per day), each roughly the size of the compressed database | 14 days (`NUQATI_BACKUP_KEEP_DAYS`) |
| Container logs | Docker's log files | Capped | 5 files of 10 MB per container |

Database size and the biggest tables:

```bash
echo "SELECT pg_size_pretty(pg_database_size(current_database()));" | docker exec -i <db-container> sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
echo "SELECT relname, pg_size_pretty(pg_total_relation_size(oid)) FROM pg_class WHERE relkind='r' AND relnamespace='public'::regnamespace ORDER BY pg_total_relation_size(oid) DESC LIMIT 10;" | docker exec -i <db-container> sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

The name `<db-container>` is the one that starts with `db-` in `docker ps --format '{{.Names}}'` (not `db_backup-...`). The `sh -c '...'` matters:
`POSTGRES_USER` and `POSTGRES_DB` exist inside the database container, so they must be expanded there, not by the shell on the server
(typed directly, `-U "$POSTGRES_USER"` would be empty on the server and the command would fail).

Plan for the disk to hold the database **plus room for about 15 dumps** (14 days plus the one being written). If the disk is more than 70 percent full, act before it reaches 90.

## 5. When something is wrong

| Symptom | First look | Usual cause and action |
|---|---|---|
| Dashboard shows an error page | Coolify: is `web` running? `docker logs <web>` | Restart `web`; if the build just changed, check the deployment log |
| Sign-in fails for everyone, `/api/v1/ready` answers `503` | `docker ps`, `docker logs <db-container>` | Database stopped or out of disk. Free disk space, start `db`. Do not delete the database volume |
| `/api/v1/ready` is `200` but the app misbehaves | `docker logs <api-container> --tail 200` | An error in the API; copy the last lines to the developer |
| Coolify says "api unhealthy" after a deployment | Deployment log, then `docker logs <api-container>` | A missing file or bad import in the new version (this happened once, in the Phase 1 incident): redeploy the previous commit |
| `api` keeps restarting and the log says `NOT adopting this database` | `docker logs <api-container> --tail 30` | The database lacks tables or columns the baseline has (listed in the log); nothing was changed. Deploy the last version that still did this (commit `56c09fe`, the merge of Phase 3.3) once (it adds what is missing by itself), then deploy the current release again |
| `api` keeps restarting and the log shows a Python or SQL error after `Running upgrade` | `docker logs <api-container> --tail 60` | A migration failed and was rolled back completely, the database is as before. Redeploy the previous commit and send the log to the developer |
| `db_backup` unhealthy | `docker logs <db_backup-container> --tail 50` | `ERROR pg_dump failed`: the database is down or the password changed. Fix it, then `docker exec <db_backup-container> /usr/local/bin/backup.sh once` |
| `db_backup` unhealthy and `docker exec <db_backup-container> /usr/local/bin/backup.sh health` says `off-server copy: ...` | `docker logs <db_backup-container> --tail 50 \| grep offsite`, then `docker exec <db_backup-container> /usr/local/bin/offsite.sh test` | The local dumps are fine; the copy to Google Drive is not. `invalid settings`: fix the named setting in Coolify. `upload ... failed`: expired or revoked Google token (a personal-account token expires after 7 days when the Google app is left in "Testing"), full Drive, or a removed Shared Drive membership: see [BACKUP_RESTORE.md](compliance/BACKUP_RESTORE.md) 2b. The copy is retried every hour by itself |
| A Ruptela or Meitrack tracker does not appear | `docker logs <teltonika-container>`: is there "Ruptela receiver listening on 5028" and "Meitrack receiver listening on 5029"? Then "Tracker connected ... make=...", "Refused tracker with an IMEI that is not registered", or nothing? | Nothing: the tracker is not reaching the port: is the port open in the firewall and published by Coolify, and is the tracker pointed at the server's address and its make's port over TCP? Refused: link the IMEI under its own make. "The compressed report (CCE) is not read": set the Meitrack tracker to send its text reports (AAA). The same `TELTONIKA_BIND_HOST` and `TELTONIKA_ALLOWED_CIDRS` apply to all three ports |
| The panic button of a tracker raises no SOS, or raises one by mistake | Vehicles > GPS hardware devices > Parameters and inputs: which input is the panic button, and does that input change when the button is pressed? | Choose the input the button is wired to, or "None" for a tracker without one. One press raises one alert; a press in records more than 30 minutes old raises none |
| A vehicle with a tracker shows no trips | Vehicles > GPS hardware devices: is "Ignition wire" Working? Is "Last seen" recent? | Not seen yet: the ignition wire (DIN1) is not connected, and trips are made from movement (above 5 km/h or the accelerometer, IO 240) until it is. Records arrived but no trips: "Make trips again" on the device. Trips are written by the `teltonika` worker, and need the API to have run migration 0046 first |
| Video Gallery or Live Video says the video storage is not set up | `docker exec <api-container> sh -c 'ls -ld /data/videos && touch /data/videos/.w && rm /data/videos/.w'` | The `nuqati_videos` volume is missing or not writable by the API's user (uid 10001). In Coolify, redeploy from `compose.yml` so the volume is created; a volume made by hand needs `chown 10001:10001`. |
| A request in the Video Gallery stays "Waiting for the camera", or Live Video ends with "The camera did not answer" | Vehicles > GPS hardware devices: the dashcam's "Last seen" | Never seen: no camera service for that brand is connected yet, or the camera's server address is not set. Seen long ago: the camera is off or out of coverage; a request waits for it for a day. |
| Vehicles with trackers all offline | Is `teltonika` unhealthy in Coolify? `docker logs <teltonika-container>` | Unhealthy: the receiver is stuck, restart it. Healthy but silent: firewall, `TELTONIKA_ALLOWED_CIDRS`, SIM or APN problem |
| Scheduled reports missing | Is `report_scheduler` unhealthy? `docker logs <report_scheduler-container>` | Unhealthy: stuck worker, restart it. Healthy: mail server settings (`last_error` of the report subscription) |
| Drivers' phones show GPS points waiting to upload, `api` log has `rate_limit REFUSED` | `docker logs <api-container> --tail 200 \| grep rate_limit` | Section 7: a limit is too tight for real traffic. Set `NUQATI_RATE_LIMIT_INGEST=log` (or `off`) and redeploy; the phones keep their points and send them afterwards |
| `api` does not start and the log says `NUQATI_MFA_...` | `docker logs <api-container> --tail 20` | A setting in section 9 is malformed (message names it). Fix it in Coolify and redeploy |
| An admin says the code step answers "unavailable" | `docker logs <api-container> 2>&1 \| grep "cannot be read"` | The key `NUQATI_MFA_KEY` differs from the one used at setup: restore it, or reset the person (section 9) |
| Many `500` answers at once, `api` log has `QueuePool limit ... reached` | `docker logs <api-container> 2>&1 \| grep -c QueuePool` | Section 8: the API ran out of database connections. It recovers by itself; send the lines to the developer. Check that `NUQATI_DB_REQUEST_SLOTS` is not `0` or very high |
| Disk nearly full | `docker system df`, section 4 | Old images and build cache: `docker image prune`. Do **not** run `docker volume prune` |

If personal data may have been exposed, switch to [compliance/INCIDENT_RESPONSE.md](compliance/INCIDENT_RESPONSE.md): the 72-hour clock starts when you become aware.

## 6. Not covered yet

- The worker checks show that a worker is alive, not that data is flowing. An alert for "no position from any tracker for N hours" would need a rule that knows what normal looks like for your fleet.
- No metrics, dashboards or automatic alerts from inside the system. The uptime monitor and Coolify notifications above are the alarms.
- Off-server backup copies are manual ([BACKUP_RESTORE.md](compliance/BACKUP_RESTORE.md) 2b).
- Database migrations (Alembic) run automatically before the API starts; there is no downgrade (undo a change with a new revision or restore a backup). The workers (`teltonika`, `report_scheduler`) do not wait for the API: on a brand-new install they log errors for the few seconds until the API has migrated, then work (the scheduler retries every 30 s, trackers resend).

## 7. Rate limits (per user)

The API limits how fast one logged-in user can call the routes that are cheap to abuse or expensive to run. The count
is kept in memory by user id, so it does not depend on the proxy setup and adds no database work. The API runs as one
process; if it is ever started with several workers, each counts separately and the effective limit is that many times
looser. A restart resets all counters.

| What | Burst, then per second | Setting | Default |
|---|---|---|---|
| GPS samples (`/mobile/trips/{id}/sample`) | 300, then 5 | `NUQATI_RATE_LIMIT_INGEST` | `log` |
| GPS samples in batches (`/mobile/trips/{id}/samples`, up to 200 per request; the phone's offline backlog) | 40, then 1 | `NUQATI_RATE_LIMIT_INGEST` | `log` |
| Safety events | 100, then 2 | same | `log` |
| Tracking heartbeats | 20, then 0.5 | same | `log` |
| Exports (xlsx, csv, pdf, handover PDF) | 10, then 0.2 (12 per minute) | `NUQATI_RATE_LIMIT_REPORTS` | `enforce` |
| Report screens (fleet, monthly, concept reports) | 60, then 1 | same | `enforce` |
| Sending a message to drivers (`POST /announcements`) | 10, then 0.05 (3 per minute) | same | `enforce` |
| Saving a service record or adding invoice files (`POST /service-records`, `/mobile/service-records`), and importing a sheet of geofences (`POST /fleet/phase4/zones/import`) | 10, then 0.05 (3 per minute) | same | `enforce` |
| Adding, replacing or removing the photo of a driver or a vehicle (`PUT` and `DELETE` on `/drivers/{id}/photo`, `/vehicles/{id}/photo`) | 20, then 0.1 (6 per minute) | same | `enforce` |
| The test notification button in the iPhone app (`POST /mobile/push/test`) | 5, then 0.02 (1 per minute) | same | `enforce` |
| The page of a shared location link (`GET /public/location-shares/{secret}`, asked every 15 s); counted per link, not per user | 120, then 1 (60 per minute) | same | `enforce` |

Values: `off` (no counting), `log` (log a line, let the request through), `enforce` (answer HTTP 429 with `Retry-After`).
An unknown value is ignored and the default applies, so a typo cannot switch protection off.

**Why ingestion starts in `log`.** The numbers come from reading the driver app (about one GPS request every 2 seconds
while driving, up to 100 in a row when it replays a backlog, a heartbeat each minute), not from measuring your fleet.
In `log` mode nothing is refused; the `api` log shows `rate_limit WOULD_REFUSE ... scope=... user=...` (at most one line
per user and scope per minute) when a user would have been. After about a week with no such lines, set
`NUQATI_RATE_LIMIT_INGEST=enforce`. With `enforce`, a refused GPS point is **not lost**: the app treats the 429 as a
temporary failure, keeps the point and sends it at its next sync (every 30 to 60 seconds). The one 429 text the app
treats as "drop this point" is never used by the server (a test checks both sides).

**Reading the log.** `docker logs <api-container> 2>&1 | grep rate_limit`. The line names the user id and the scope only;
no name, e-mail or location.

**If people are refused who should not be.** Set the setting to `log` (or `off`) in Coolify and redeploy; the limits
themselves are in `backend/app/rate_limits.py` (`RULES`) and need a code change to move.

**Measured in CI.** The job "Load test (GPS ingestion)" runs the real API against PostgreSQL with up to 400 simulated phones
(about 200 requests per second), 300 phones at the same instant, a 100-sample backlog replay, an abusive client, and exports during ingestion, and prints a
table (throughput, latency, API CPU and memory, database connections) in its summary page. It runs on a shared GitHub runner,
so read it as "where does this design start to slow down", not as a promise about your server. See `ops/loadtest/README.md`.

**Not covered:** login and password reset (they have their own database-backed throttling, `auth_limits.py`), the
tracker receiver (a TCP service for hardware trackers, protected by `TELTONIKA_ALLOWED_CIDRS`), and unauthenticated
routes (public branding, shared live-location links, the WhatsApp webhook).

## 8. Many requests at once (database connections)

The API keeps a small pool of database connections (5, plus up to 10 more when busy) and runs each request on one of 40
worker threads. A request needs several of those threads one after another and keeps its connection from the login check until
it has finished. When a few hundred requests arrived in the same instant (for example every phone uploading its backlog right
after the API restarted), the first CI load test showed the workers all waiting for a connection while the requests that owned
the connections waited for a worker: the API did nothing for 30 seconds, then answered the waiting requests with HTTP 500
(`QueuePool limit of size 5 overflow 10 reached` in the `api` log), and then did it again. Phones keep their data and retry, but
the API was unusable for minutes.

Since Phase 4.1 a request is admitted only when a slot is free; the others wait in the event loop (no thread, no connection)
for milliseconds. By default there are 10 slots, which is the 15 connections minus 5 kept free for the readiness check
(`/api/v1/ready`), routes that open their own connection, and the migration. The CI job "Load test (GPS ingestion)" fires 300
phones at the same instant (scenario "burst") and fails if any request is lost.

| Setting | Default | Meaning |
|---|---|---|
| `NUQATI_DB_POOL_SIZE` | 5 | Connections kept open. |
| `NUQATI_DB_MAX_OVERFLOW` | 10 | Extra connections opened when busy and closed afterwards. |
| `NUQATI_DB_REQUEST_SLOTS` | pool total minus 5 (at least 1) | Requests handled at once. `0` switches the limit off (only for experiments; it brings the stall back). |

Leave them empty. Raise `NUQATI_DB_POOL_SIZE` only together with the database's `max_connections` (PostgreSQL default 100;
the API, the tracker receiver, the report scheduler and the backup job each take some). A request count above the pool total
minus 1 is lowered automatically with a warning, because that is the setting that stalls.

**How much one API process serves.** On the CI runner (shared, 4 vCPU) one process handled about 140 to 170 GPS samples per second
in two runs, roughly 280 to 340 phones that are driving at once (one sample every 2 seconds). Above that the requests wait
their turn (400 phones: median answer 2 to 3 seconds) and none fails or is lost. If the fleet grows toward that size, tell the developer before it is
reached: the next step is a second API process, which also needs the per-user limits to move out of memory.

**Reading it in production.** `docker logs <api-container> 2>&1 | grep -c "QueuePool"` should be `0`. If it is not, send the
lines to the developer. Slow answers under load with no such lines mean the requests are queuing for a slot: the database
or the server is the limit, not the setting.

### Idle connections between the proxy and the API (December 2026)

The API keeps an idle connection open for 75 seconds (`--timeout-keep-alive 75` in `backend/Dockerfile`); the proxy in front of it
(`web/Caddyfile`) closes its idle connections to the API after 30 seconds. The proxy must always be the first to close. With the
API's own default of 5 seconds it was the other way round: a request could be sent on a connection the API had just closed and
fail without any line in the API's log. In the CI load test this showed as 10 to 20 of 900 burst requests without an answer.
If another proxy is ever put directly in front of the API, give it an idle time under 75 seconds.

## 9. Two-step sign-in (authenticator app) for dashboard accounts

Since Phase 4.3 a dashboard account (not a driver) can be protected with a 6-digit code from an authenticator app (Google or Microsoft
Authenticator, Authy, 1Password and so on) in addition to the password. **Nothing changes until `NUQATI_MFA_KEY` is set.**

| Setting (Coolify) | Default | Meaning |
|---|---|---|
| `NUQATI_MFA_KEY` | empty = off | At least 32 characters (`python -c "import secrets; print(secrets.token_urlsafe(48))"`). Switches the feature on and encrypts the stored authenticator secrets (AES-256-GCM). **Keep it in the password manager**, like the backup passphrases. It is not the token-signing secret: an emergency rotation of `NUQATI_AUTH_SECRET` does not affect it. |
| `NUQATI_MFA_REQUIRED_ROLES` | empty = nobody is forced | For example `super_admin,company_admin`. A person in such a role who has not set it up is taken to the setup screen right after the password and gets in only when it is finished. Allowed roles: `super_admin`, `workshop_staff`, `company_admin`, `fleet_manager`, `representative`. |
| `NUQATI_MFA_KEY_PREVIOUS` | empty | Only while changing the key (below). |
| `NUQATI_MFA_ISSUER` | `Nuqati` | The name the authenticator app shows. |

A wrong combination (a role list without a key, a key shorter than 32 characters, an unknown role) stops the API at start, and the log says which
setting is wrong.

**Switching it on (recommended order)**
1. Before the first deploy of this version take a backup (`docker exec <db_backup-container> /usr/local/bin/backup.sh once`): that start applies the first real database migration (0002, two new tables; additive, rolled back completely if it fails, and the API then stays down until it is fixed).
2. Set `NUQATI_MFA_KEY` only, redeploy. Everyone still signs in as before.
3. Every super admin opens **My account**, then **Two-step sign-in**: types the shown key into the authenticator app (or opens the link on the same phone),
   enters the first code, and **saves the 10 recovery codes** (shown once; print or put in the password manager).
4. Check that each of them can sign out and in again with a code.
5. Set `NUQATI_MFA_REQUIRED_ROLES` (start with `super_admin`, later add `company_admin`), redeploy. A person who has not set it up is led through the setup after their password.
   Until a person has finished the setup, only their password protects the account, and whoever signs in first with that password can set up the
   authenticator (the setup screen asks for nothing more). So enrol the people of a newly required role yourself, the same day, and look at the audit
   trail (`auth.mfa_enroll`) for setups nobody expected; a super admin can reset an account that was enrolled by the wrong person.

**People**
- Signing in: e-mail and password, then the 6-digit code. A recovery code works instead of a code, once. A code is accepted for 30 seconds
  either side of the phone's clock and only once; if it is refused, wait for the next code and check the phone's time is automatic.
- 5 wrong codes in a row lock the second step for 15 minutes, 30, 60 and so on up to 24 hours (a right code resets the counter). The password
  alone is never enough for an enrolled account.
- A new phone: **My account**, **Change authenticator** (needs the password and a code from the old phone). A role that is required cannot switch it off.
- Lost phone, recovery codes available: sign in with a recovery code, then change the authenticator.
- Lost phone and no recovery codes: a super admin opens the user (Users and access, edit) and presses **Reset two-step sign-in**. It ends the person's
  sessions; they sign in with the password and set it up again.
- The last super admin lost everything: on the server, `docker exec -it <api-container> python -m app.mfa_tools reset person@example.com`
  (`status` instead of `reset` shows whether it is on). It is recorded in the security audit trail.
- The password-reset e-mail does **not** switch the second step off: a stolen mailbox alone is not enough.
- Manager app: asks for the code after the password. A person who must set it up does that once in the web dashboard; the app says so.

**The key**
- If `NUQATI_MFA_KEY` is lost or changed without keeping the old one, the authenticator secrets cannot be read. Enrolled accounts are then **not** let in with
  the password alone: the code step answers "unavailable" (HTTP 503, and `auth.mfa` with outcome `error` in the audit trail). Put the old key back, or reset each
  person (button or command above).
- Changing the key without anyone being reset: set `NUQATI_MFA_KEY_PREVIOUS` to the old value and `NUQATI_MFA_KEY` to the new one, redeploy; each person's secret
  is re-encrypted with the new key at their next sign-in; after everyone has signed in once (or after 30 days), remove the previous key.
- A database backup contains the encrypted secrets and the hashed recovery codes, not the key. Restoring a backup on a new server needs the same key (BACKUP_RESTORE section 1).

**What to look at.** The security audit trail (super admin) has `auth.login` with outcome `pending` (password right, code still to come), `auth.mfa` (ok, failed,
locked, error), `auth.mfa_enroll`, `auth.mfa_recovery`, `auth.mfa_disable` and `auth.mfa_reset`. Many `failed` rows for one account mean someone knows the password.

## 10. A driver cannot sign in (lost phone, reinstalled app, forgotten password)

A driver account is tied to **one phone at a time**. A second phone, or the same phone after the app was deleted and installed
again, is refused with "already signed in on another device" until the first one is released. Super admins and company admins
fix this in the platform, with no server access:

**Drivers**, open the driver, section **Phone sign-in & password**.

| Situation | What to do |
|---|---|
| Lost or replaced phone, or the app was reinstalled, and the driver sees "already signed in on another device" | **Sign out driver's phone.** The old session ends at once; the driver signs in again on any phone. |
| The driver forgot the password | **Reset password**, "Create a temporary password". It is shown **once**: give it to the driver privately (a call or in person, not a group chat). Right after signing in with it, the app asks the driver to choose their own password (it cannot be skipped). |
| "Too many attempts" after wrong passwords | **Unlock sign-in.** The driver can try again at once instead of waiting (up to 5 minutes). |
| Phone lost and the password may be known to someone else | **Reset password** with "Also sign out the driver's phone" ticked (it is by default). |

Notes:
- A temporary password cannot be shown again. If it is lost, make a new one.
- Resetting a password ends the driver's current sign-in immediately (every token stops working).
- Both actions are in the security audit trail (`driver.device_release`, `driver.password_reset`). The password itself is never stored there.
- A driver with no app login yet shows "no app login"; create the login first (Add driver, or link an existing one).
- Every password an administrator chooses (a new driver, a reset, a typed one) is temporary: the app asks for the driver's own at the
  next sign-in. The server does not refuse the driver's uploads meanwhile, so trips and GPS are never lost.
- Making a driver **inactive** or **archived**, or changing the Iqama the driver signs in with, signs the phone out at once. Making the
  driver active again does not bring the old sign-in back: the driver signs in again.
- Same actions by API: `GET /api/v1/drivers/{id}/device-session`, `POST /api/v1/drivers/{id}/release-device-session`,
  `POST /api/v1/drivers/{id}/reset-password` (body `{}` for a generated password, or `{"new_password": "...", "release_device": true}`),
  `POST /api/v1/drivers/{id}/unlock-sign-in`.

**Dashboard accounts** (Users & Access, the row's menu; a company admin may do the same for the fleet managers and representatives of
the company, by API):

| Situation | What to do |
|---|---|
| Forgot the password | **Send password reset link.** The account's e-mail gets the same one-time link as "Forgot password?" (30 minutes). The link is never shown to the administrator. Needs the e-mail settings (`NUQATI_SMTP_*`, `NUQATI_PUBLIC_ORIGIN`). |
| "Too many attempts" | **Unlock sign-in.** |
| Someone left the company | **Deactivate.** Every sign-in ends at once, including "Keep me signed in"; turning the account on again later needs a new sign-in. |

An account an administrator made with a password (`POST /api/v1/users`) must choose its own password before anything else: the
dashboard shows only that form, and the API answers `403` with `password_change_required` (also in the `X-Nuqati-Code` header) to
everything except `POST /api/v1/account/password`, `GET /api/v1/auth/me` and `POST /api/v1/auth/logout`. An invitation does not need
this: the person chooses the password in the invitation link. By API: `POST /api/v1/users/{id}/send-password-reset`,
`POST /api/v1/users/{id}/unlock-sign-in`. Audit trail: `auth.password_reset_sent`, `auth.sign_in_unlocked`.

## 11. A trip has gaps or a jump (reading App Diagnostics)

A route with few points and a straight line across the map means the app **recorded nothing** for a while. It is not wrong
positions. To see why, open **Maintenance, App Diagnostics**, search the driver's name or plate, and read the lines around the time of
the trip. Times are shown in UTC (Riyadh is +3 hours). Lines starting `GPS_NATIVE_` come from the phone's own GPS recorder and are
copied in with the time they really happened. They carry no position, only numbers and true/false:

| Line | What it tells you |
|---|---|
| `GPS_NATIVE_SUSPENDED delayed_s=N` | The phone **froze the app** for N seconds (battery saving, sleep). Not a GPS problem; fix the phone's battery setting. |
| `GPS_NATIVE_GAP_STARTED silent_s=N ...` then `GPS_NATIVE_GAP_ENDED gap_s=N provider=...` | GPS gave no position for that long. `gps=false` means the phone's GPS was switched off; `interactive=false` means the screen was off. |
| `GPS_NATIVE_SCREEN_OFF` / `GPS_NATIVE_SCREEN_ON screen_off_s=N` | When the screen went off and on. A suspension that ends exactly at screen-on is the phone sleeping. |
| `GPS_NATIVE_SERVICE_DESTROYED`, `GPS_NATIVE_SERVICE_COMMAND restart_by_system=true` | Android stopped the tracking service and restarted it: the app was killed in the background. |
| `GPS_NATIVE_AVAILABILITY available=false` | Google's location service said it cannot work out a position right now (indoors, tunnel, location setting). |
| `GPS_NATIVE_FALLBACK`, `GPS_NATIVE_RESTARTED` | The app tried a second GPS source, then restarted the listener, after the first went quiet. |
| `TRIP_NATIVE_START_BLOCKED owner_not_verified` | A trip could not start because the driver had not selected a vehicle. Nothing uploads until a plate is chosen. |
| `NETWORK_ROUTE_CHANGED vpn_active=true/false` | Whether a VPN was on. A VPN can delay uploads, not GPS capture. |

On a phone that suspends the app: in Android Settings, Apps, Nuqati, Battery, choose **Unrestricted** (wording differs by brand; some also
have "Auto-start" or "lock in recents" in the battery or security menu). `GPS_MONITOR_STALE_FIX` is a line of the old GPS monitor and, in
app versions before this change, repeated every 45 seconds even when tracking was fine; ignore it as evidence.

The phone keeps only its newest few thousand records (roughly a day or two of active tracking). After the app is updated, the last three
days still on the phone are copied in over the first minutes; the server does not accept events older than 14 days.

## 12. Releasing a driver app update (Google Play)

The driver app asks Google Play for a newer build, so drivers do not depend on Play's own auto-update schedule. Nothing installs
without the driver seeing Play's own screen: Android does not allow an app to update itself silently. (Only phones managed by a company
MDM can be updated with no notice at all.)

**To release:** run the workflow **Build Nuqati Driver signed AAB (Google Play)**. Its version code is the run number, so every run is higher
than the last. With the upload set up (section 15) the build arrives in Google Play by itself, on the track you pick when you start the run
(*internal* by default). Without it, download the AAB from the draft GitHub release and upload it in Play Console. Either way, a person rolls
it out to drivers in Play Console.

**What the driver sees**, from the first time Play has told the phone about the new build:

| Situation | Driver sees |
|---|---|
| A normal update (priority 0) | At the next app start, or within a few minutes while the app is open: one small Play question ("Update?"). After Yes it downloads in the background, and a banner on the Home tab says **A new version of Nuqati is ready, Restart to update**. |
| The phone has known about the build for **7 days** and it is still not installed | Play's full-screen update that blocks the app until it finishes. |
| An urgent release (priority 4 or 5) | The same full-screen update straight away. Play Console cannot set the priority; it is set with the Google Play Developer API (`inAppUpdatePriority` on the release). |
| The driver says No | Asked again after 24 hours. |
| A trip is in progress | Nothing, ever. The check, the question, the banner and the restart button all wait until the trip has ended. |

After an update the tracking service restarts by itself (the app already restarts it after a phone reboot or an app update).

**Testing it.** In-app updates only work on a copy installed **from Play**, not on a sideloaded APK. Install version N from the Play
internal-testing link, publish version N+1 (a higher version code) to the same track, then open the app: the question appears once Play
has propagated the new build, which can take from minutes to a few hours. Google's guide: developer.android.com/guide/playcore/in-app-updates/test

**In App Diagnostics:** `APP_UPDATE_AVAILABLE choice=flexible|immediate code=N priority=N stale_days=N`, `APP_UPDATE_DOWNLOADED`,
`APP_UPDATE_RESTARTING`, `APP_UPDATE_DECLINED`, `APP_UPDATE_FAILED`, and `APP_UPDATE_UNAVAILABLE reason=...` (the phone's copy did not
come from Play, or Play is not available: expected for test APKs). A phone that never shows `APP_UPDATE_AVAILABLE` for a published build is
either still on a version older than this feature, or Play has not offered it yet.

**Not included:** phones on versions older than this feature keep updating only through Play's normal auto-update until they have the
first build that contains it. There is no server-side "minimum version" block yet (an app below the minimum would be stopped and sent to
the Play page); say so if you want it.

## 13. Subscriptions (billing)

Subscriptions are **off** until a super administrator switches them on, so nothing described here happens on a fresh install.

**Switching on and the settings.** Dashboard, *Subscription* (super administrator): tick *Subscriptions are switched on*, check the numbers (currency, free trial days, the price of one vehicle for one month, the discounts for paying 3 months and a year at a time, the tax, the grace days, how many days before a period its invoice is issued), look at the example line under them, and *Save settings*. It asks first. Every company then gets a free trial that starts on the later of the day it was created and the day billing was **first** switched on. Companies are listed with their standing; *Manage* opens one.

**What a manager sees.** *Subscription* shows the standing (free trial, active, payment overdue, paused, ended), the plans with their price including tax and what a longer period saves, and the invoices. A banner appears on every page only when something needs attention (trial ending within 7 days, an invoice ready, a late payment, paused). Invoices are issued the first time somebody opens the page or the list of companies after the issue date, so no job has to run.

**When money arrives (bank transfer, cash).** *Subscription*, *Manage* the company, *Record payment* on the open invoice: choose how it was paid and (optionally) type the transfer number as the reference, *Confirm payment*. The company's standing changes at once. A wrong invoice is cancelled with *Cancel invoice* (a reason is required); the next one is issued again on the next visit. Do not type a card number or any secret in the reference (it is stored as typed, and shown to the company on its invoice).

**A company is paused.** After the trial (or a paid period) plus the grace days without payment, the managers of that company can still read everything and open *Subscription*, but every change is refused with "402 Payment Required". The drivers' apps keep recording trips and the super administrator is never paused. To let the company continue: if the open invoice is for a period that is still running, recording its payment lifts the pause at once. If that invoice's period has already ended (the company stayed paused longer than the period), recording it does **not** lift the pause, because it pays for time that has gone: use *Start billing again from today* below. You can also *Add the days* to its trial, or tick *Free of charge*.

**A company that was paused for a long time and is coming back.** Open *Manage*, press *Start billing again from today*. Open invoices are cancelled, a new invoice is issued for the period that starts now, and the company has the grace days to pay it. (Recording the payment of an invoice whose period is already over would have the company pay for months it was paused and still leave it paused.)

**Switching billing off** lifts every pause at once. The stored trial and invoice dates keep running, and switching it on again gives no new trial.

**Good to know.** The price is for the vehicles a company has when the invoice is issued (no proration; the next invoice counts a vehicle added mid-period). The invoices are payment requests, not tax invoices. Billing is not rate limited, so a paused manager can always open it. There is no card gateway yet: when one is added it will call the same *record payment* step, with its keys kept on the server only. In the security audit (`security_audit`) every change appears as `billing.*` with who, which company and what changed, never the reference text.


## 14. Notifications on the iPhone (push)

*Android phones: section 16. The two work side by side; the same message tells both.*

A driver with the iPhone app gets a notification when a manager sends a message, also when the app is closed. The notification only says
that there is a new message (in the language the app was set to); the message itself is read in the app. Nothing is sent until you do the
steps below, and nothing breaks without them: messages still reach the app's inbox when the driver opens it.

**Set up (once).**
1. At developer.apple.com, *Certificates, Identifiers & Profiles*, *Keys*, press **+**, name it *Nuqati push*, tick **Apple Push Notifications
   service (APNs)**, continue, register, and **download** the `AuthKey_XXXXXXXXXX.p8` file (Apple lets you download it once). Write down the
   **Key ID** (10 characters, also in the file name). This is not the App Store Connect key used for TestFlight; that one cannot send notifications.
2. Your **Team ID** (10 characters) is under *Membership details*.
3. In Coolify, for the `api` service, set `NUQATI_APNS_KEY` (the file as one line of base64: `base64 -w0 AuthKey_XXXXXXXXXX.p8` on Linux,
   `base64 -i AuthKey_XXXXXXXXXX.p8` on a Mac; pasting the whole file also works), `NUQATI_APNS_KEY_ID` and `NUQATI_APNS_TEAM_ID`. Two more
   settings exist and normally stay empty: `NUQATI_APNS_TOPIC` (default `sa.alriadah.nuqati.driver`, the app's bundle identifier) and
   `NUQATI_APNS_ENVIRONMENT` (default `production`, which is right for TestFlight and the App Store; `sandbox` only for an app run from Xcode).
4. Redeploy `api`. A wrong or half-filled setting does not stop the API: the `api` log says `push is switched off: ...` once, with what to fix.
5. On an iPhone with a build that has push (the TestFlight build made after this change), sign in, allow notifications when iOS asks, close
   the app completely and send a message from the dashboard to that driver. (The app has no test button any more; the `api` log lines that
   start with `push:` say what happened to a send.)

**If the notification does not arrive.** *Not set up on the server*: step 3 or 4. *This phone has not registered*: notifications are switched off for
Nuqati in the iPhone's Settings, or the build has no push (the App ID needs the *Push Notifications* capability, which Xcode adds when the
build is signed; if the TestFlight run stops at signing with a message about push, enable it under Identifiers). *Apple refused* with
`InvalidProviderToken`, `ExpiredProviderToken` or `TopicDisallowed`: the key, Key ID, Team ID or topic do not belong together.
`BadDeviceToken`: the environment is wrong (a TestFlight build is `production`). The log lines start with `push:` and never contain a
key, a phone's address or a message.

**What is kept.** One row per phone (`push_devices`): the address Apple gave it, the driver, the app language, when it registered and when
it was last used. It is deleted when the driver signs out of the app, when Apple says the app was removed, when the driver is deleted, and when
the phone has not registered for 180 days. Rotating the key: [compliance/SECRET_ROTATION.md](compliance/SECRET_ROTATION.md).

## 15. Releasing to Google Play without uploading by hand

Both Android release workflows (**Build Nuqati Driver signed AAB (Google Play)** and **Build Nuqati Manager signed AAB (Google Play)**) build
and sign the bundle, save a copy in a draft GitHub release, and then upload it to Google Play by themselves. The track is a choice when you
press *Run workflow*:

| Track | What happens |
|---|---|
| `alpha` (default) | **Closed testing.** The build is live for your closed testing group (the track Google Play names `alpha`). |
| `internal` | Internal testing: live for your internal testers within minutes. |
| `beta` | Open testing. |
| `production` | Uploaded as a **draft**. Nothing reaches drivers until you open Play Console > Production, check the release and press **Roll out**. |
| `skip` | Only the draft GitHub release, as before. |

If you made your own closed testing track in Play Console (not the default one), type its exact name in *custom_track*; it wins over the
choice above. Leave it empty otherwise.

### Moving a tested build from closed testing to production

Do not rebuild. Run **Google Play tracks (show, promote to production)** from the Actions page:

1. *action* `show` lists every track with its version code and state, and changes nothing. Look at it first: the build you tested should be
   on `alpha`.
2. *action* `promote`, *from_track* `alpha`, *to_track* `production` puts that same build (same version code) on production as a **draft**.
   Then open Play Console > Release > Production, check it and press **Roll out**, as for any production release.
3. Tick *roll_out_now* only if you want it live for everyone at once without that last look. Unticked is the safe default.

The workflow can do the same for the manager app (*app* `manager`). It needs the same `PLAY_SERVICE_ACCOUNT_JSON` secret and, for production,
the permission **Release to production, exclude devices, and use Play App Signing**.

**Production access.** A new personal Google Play developer account must first run a closed test (Google asks for a minimum number of
testers for a minimum number of days) and then apply under Play Console > Dashboard > *Apply for production access*. Until Google grants
it, a promotion to production is refused; the run says so, and nothing changes. The workflow cannot apply for it for you.

Until the secret below exists the upload step does nothing and the run still succeeds, so releases work exactly as before. The upload is a
small script, `ops/android/play_upload.py` (standard library only, no third-party action), tested against a fake Google in
`backend/test_play_upload.py`.

**One-time setup (about 20 minutes):**

1. **The app must already exist in Play Console with one bundle uploaded by hand.** Google's API cannot make the first upload of a new app.
   If a version of the driver (and later the manager) app is already in any track, you are past this.
2. **Make the robot account.** In Google Cloud (console.cloud.google.com) use any project, or create one. *APIs & Services > Library*:
   enable **Google Play Android Developer API**. *IAM & Admin > Service Accounts > Create service account*, name `nuqati-play-upload`; it needs
   no Google Cloud role. Open it > *Keys > Add key > Create new key > JSON*: a file downloads. Note the account's e-mail address
   (`nuqati-play-upload@<project>.iam.gserviceaccount.com`).
3. **Let it into Play Console.** Play Console > *Users and permissions > Invite new users*: paste that e-mail address. Under *App permissions*
   add the driver app (and the manager app); give it **Release apps to testing tracks**, and **Release to production, exclude devices, and use
   Play App Signing** only if you will use the `production` track. Send the invitation. Google can take a few hours to apply new permissions;
   if the first run says HTTP 403, wait and run again.
4. **Give GitHub the key.** Repository > *Settings > Secrets and variables > Actions > New repository secret*: name
   `PLAY_SERVICE_ACCOUNT_JSON`, value = the whole content of the downloaded JSON file (one line of base64 also works). Then delete the
   downloaded file from your computer: the secret is the only copy that should exist.
5. **Run the workflow.** The run summary gets a *Google Play* section with the version code; Play Console > *Testing > Closed testing*
   shows the release (with the default track).

**If a run fails at *Upload the signed AAB to Google Play*:** the signed bundle is already in the draft GitHub release, so nothing is lost.
The log says what Google answered and what to fix:

| Message | Meaning |
|---|---|
| HTTP 403 / "does not have permission" | The robot account is not invited to this app with release rights (step 3), or Google has not applied it yet. |
| HTTP 404 / "Package not found" | The package name is wrong (`DRIVER_APPLICATION_ID`), or the app has no first upload made by hand (step 1). |
| "has not been used in project ... or it is disabled" | Enable the API of step 2 in the project that owns the robot account. |
| "Google refused the service-account sign-in" | The secret is not the complete, current JSON key. Make a new key and replace the secret. |
| "version code ... already" | That number was uploaded before. Start a new run (the driver's number is the run number; the manager's you type). |
| "signed with a different key" | The bundle is signed with another key than Play expects for this app. |
| HTTP 400 "Precondition check failed" on `production` | Google will not accept a production release for this app and gives no reason. The upload is fine (a build that is live on closed testing is refused the same way, also by *Google Play tracks > promote*). Usual cause for a personal developer account made after 13 Nov 2023: it must first run a closed test with at least 12 testers opted in for 14 days in a row, then press *Apply for production access* on the Play Console Dashboard. Otherwise something in the app setup is unfinished (store listing, content declarations, countries). Play Console > Release > Production > *Create new release* names exactly what is missing. Until then use `alpha`; the signed bundle is also in the draft GitHub release. Nothing changes in Play when this happens. |
| "This app has no track with that name" | The track name is wrong. Run *Google Play tracks* with action `show` and copy the name (closed testing is `alpha`). |
| "nothing to promote" | The source track has no live release (a draft there has to be rolled out first). Run `show` to see what is where. |
| "still a draft ... uploading it as a draft" | Not an error: a brand-new app that Google has not yet published accepts only draft releases. Roll it out in Play Console. |

**Safety.** The key can publish to your store, so it lives only in the GitHub secret, is never printed, and the upload runs only when you
start the workflow by hand. To replace it: make a new key in Google Cloud, update the secret, delete the old key (see
`docs/compliance/SECRET_ROTATION.md`).

## 16. Notifications on Android phones (push)

A driver with the Android app gets a notification when a manager sends a message, also when the app is closed or the phone is asleep. The
notification only says that there is a new message (in the language the app was set to); the message itself is read in the app. Before this,
an Android phone found a message only while the tracking service ran or the app was open. Nothing is sent until you do the steps below, and
nothing breaks without them: the app behaves exactly as before.

Google's push service (Firebase Cloud Messaging, free) carries it. The notification passes through Google's servers with the phone's
registration token and the generic sentence; the message text never does.

**Set up (once, about 20 minutes, no card needed):**
1. Go to console.firebase.google.com, **Add project** (any name, for example *Nuqati*; Google Analytics is not needed, switch it off).
2. In the project: the gear > *Project settings* > *General* > **Add app** > the Android icon. **Android package name** = the driver app's
   package (the value of the GitHub variable `DRIVER_APPLICATION_ID`, the same name as in Play Console). The nickname is free; skip the
   certificate field. Press *Register app*, then **Download google-services.json**. Skip the remaining screens.
3. *Project settings* > **Service accounts** > *Generate new private key*: a second JSON file downloads. This one is the server's key.
4. In GitHub (*Settings > Secrets and variables > Actions > New repository secret*): name `DRIVER_GOOGLE_SERVICES_JSON`, value = the whole
   content of `google-services.json` (step 2). It is not a password, but it is configuration of your project, so it lives in the secret.
5. In Coolify, for the `api` service, set `NUQATI_FCM_SERVICE_ACCOUNT` = the file of step 3 as one line of base64 (`base64 -w0 key.json` on
   Linux, `base64 -i key.json` on a Mac; pasting the whole file also works). `NUQATI_FCM_PROJECT_ID` normally stays empty. Redeploy `api`. A
   wrong or half-filled setting does not stop the API: the log says `android push is switched off: ...` once, with what to fix.
6. In Google Cloud (console.cloud.google.com, the same project; its name is the project id), *APIs & Services > Library*: make sure
   **Firebase Cloud Messaging API** is *Enabled* (new projects have it on).
7. Delete both downloaded files from your computer.
8. Build the app: run **Build Nuqati Driver signed AAB (Google Play)** (or the test APK workflow) after step 4. The log of the step
   *Prepare Firebase for push notifications* says `push notifications are built into this app`. Install the new build.
9. On an Android phone with that build: sign in, allow notifications when Android asks, close the app completely and send a message from the
   dashboard to that driver. (The app has no test button any more; the `api` log lines that start with `push:` say what happened to a send.)

**If the notification does not arrive.** *Not set up on the server*: step 5. *This phone has not registered*: the build was made without step 4 (the
step in step 8 says so), notifications are switched off for Nuqati in Android's settings, or the phone has no Google Play services. *Google
refused* with `SENDER_ID_MISMATCH`: the app's `google-services.json` and the server's key are from different Firebase projects (use files from
the same project). `PERMISSION_DENIED` or `SIGN_IN_FAILED`: step 6, or the key was made for another project. `UNREGISTERED` is normal after the
app was removed from a phone (the server forgets that phone). Battery savers of some makers (Xiaomi, Huawei, Oppo and similar) stop
notifications of apps that were swiped away; allow Nuqati to run in the background in the phone's battery settings. The log lines start with
`push:` and never contain a key, a phone's token or a message.

**What the driver sees.** While the app is closed, one notification "Nuqati: You have a new message from your company." appears at once. When
the app next looks at the inbox (the tracking service does every minute) it replaces it with one notification per message that shows the start of
the text; a second "new message" before that replaces the first instead of stacking. Tapping it opens the app.

**What is kept, and Play's data-safety form.** The same table as for iPhones (`push_devices`): one row per phone with its Firebase registration
token, the driver, the language, when it registered and when it was last used, deleted at sign-out, when Google says the app was removed, with the
driver and after 180 days. Because Firebase gives the app an installation identifier, the **Data safety** form in Play Console must say that the app
collects *Device or other IDs*, used for *App functionality*, not shared for advertising. Rotating the key:
[compliance/SECRET_ROTATION.md](compliance/SECRET_ROTATION.md).


## 17. Photos and invoices: how big they are stored, and shrinking the old ones

Every handover photo and every invoice or warranty picture is made smaller by the server before it is stored
(`backend/app/image_shrink.py`), whatever sent it (the driver app, an older app, the dashboard):

| Picture | Longest side | JPEG quality | Typical size |
|---|---|---|---|
| Handover photo (8 to 20 per inspection) | 1280 px | 60 | 40 to 150 KB |
| Invoice, warranty card | 1600 px (text stays readable) | 62 | 100 to 250 KB |

It is turned upright, its metadata is removed (camera model, GPS position, thumbnail), and a PNG becomes a JPEG when that is
smaller. A picture that is already small and clean is stored as it came. PDFs are never changed. The driver app also takes
smaller pictures to begin with (handover 1100 x 850 at quality 42, invoices 1500 px at quality 55), so uploads are fast.

**Pictures stored before this change** stay as they were until you shrink them once (take a backup first):

```
docker compose exec api python -m app.shrink_stored_images            # dry run: prints how many and how many MB, changes nothing
docker compose exec api python -m app.shrink_stored_images --apply    # rewrites them, 50 per transaction; safe to stop and rerun
```

A second run finds nothing to do. PostgreSQL reuses the freed space for new rows on its own. To make the database file itself
smaller, run at a quiet hour (it locks each table while it runs):

```
docker compose exec db psql -U "$POSTGRES_USER" "$POSTGRES_DB" -c 'VACUUM FULL handover_photos; VACUUM FULL vehicle_service_attachments;'
```

## 18. The root account (platform owner)

One Super Admin can be marked as the **root** account, above the other Super Admins:

    root  >  Super Admins  >  company admins, fleet managers, representatives, workshop staff, drivers

- Only the root creates, promotes, demotes, edits, deactivates, deletes or resets the two-step sign-in of a Super Admin.
- Nobody can change the root's role, company or access, deactivate it, delete it or reset its two-step sign-in from the
  dashboard; the root can change its own name.
- Until a root is set, Super Admins keep the powers they had before.

Set it once on the server (the account must already be an active Super Admin):

```
docker compose exec api python -m app.make_root owner@example.com
```

Running it again with another Super Admin's email moves the root there (there is always exactly one). In the dashboard,
Users & Access has a **Platform administrators** view that lists the root, the Super Admins and the workshop staff, who belong
to no company; the root shows a **Root** badge.

## 19. The driver's card in Apple Wallet

The iPhone app offers "My card in Apple Wallet" (Settings) only when the API can sign cards. Apple requires a **Pass Type ID
certificate**; until it is set, `GET /api/v1/mobile/wallet/card` answers 503 and the app shows no button.

**The simple way, from the dashboard (no Mac, no commands).** After registering the Pass Type ID (step 1 below), sign in as the
Super Admin, open Companies > "Apple Wallet card", and: press "Create signing request" (a file is saved), upload that file at Apple
(Certificates > "+" > Pass Type ID Certificate), download the `.cer`, and upload it in the same panel. The private key is made on
the server, kept sealed with `NUQATI_AUTH_SECRET`, and never leaves it; the Pass Type ID and the team are read from the
certificate. If `NUQATI_AUTH_SECRET` is ever changed, the stored key can no longer be opened: create a new request and certificate.
The steps below are the other way, through the server's settings, which wins when both are set.

1. developer.apple.com > Certificates, Identifiers & Profiles > **Identifiers** > "+" > **Pass Type IDs**. Register an identifier
   that starts with `pass.`, for example `pass.sa.alriadah.nuqati.driver`.
2. Make a certificate signing request. On a Mac: Keychain Access > Certificate Assistant > "Request a Certificate From a
   Certificate Authority" > "Saved to disk". On any computer with OpenSSL:
   `openssl req -new -newkey rsa:2048 -nodes -keyout pass.key -out pass.csr -subj "/CN=Nuqati Pass"`.
3. **Certificates** > "+" > under Services, **Pass Type ID Certificate** > choose the Pass Type ID > upload the request > download
   `pass.cer`.
4. Make the `.p12` (the certificate with its private key). On a Mac: open `pass.cer`, then in Keychain Access > My Certificates,
   right-click the certificate > Export > `.p12` with a password. With OpenSSL:
   `openssl x509 -inform DER -in pass.cer -out pass.pem` then `openssl pkcs12 -export -inkey pass.key -in pass.pem -out pass.p12`.
5. Download Apple's "Worldwide Developer Relations - G4" intermediate certificate (.cer) from apple.com/certificateauthority.
6. In Coolify, for the `api` service, set `NUQATI_WALLET_PASS_TYPE_ID`, `NUQATI_WALLET_TEAM_ID`, `NUQATI_WALLET_CERT_P12_BASE64`
   (`base64 -w0 pass.p12` on Linux, `base64 -i pass.p12` on a Mac), `NUQATI_WALLET_CERT_PASSWORD` and `NUQATI_WALLET_WWDR_BASE64`
   (the G4 file, base64 the same way). Redeploy the API.
7. Add each workshop as a Geofence Location zone of type "workshop" (the card comes to the lock screen near the first ten).

**What the card shows, and its QR code.** On Workshop Requests > "Wallet card", the company's admin (or the Super Admin) chooses
which parts are on his drivers' cards: the score, the vehicle, the service reminders, the awards and the QR code. The name and the
company are always there. The QR code is a link to this server (`/api/v1/public/wallet/scan/<signed code>`; it needs
`NUQATI_PUBLIC_ORIGIN`). When someone scans it, the visit is recorded (the same page lists the scans: time, plate, vehicle, odometer,
last service) and WhatsApp opens on the scanner's phone with a message already written to the workshop's number (Workshop contacts >
Manager, else Mechanic): the time, the plate, the company, the vehicle, the odometer and the last five services. The person presses
Send; the server itself cannot send WhatsApp messages. With no number set, the scan is recorded and a short page is shown. The
message never names the driver. A driver sees a change the next time he adds or updates his card.

**The same card in Google Wallet (Android).** Set up once by the Super Admin on Companies > "Google Wallet card (Android)":
1. In the Google Pay & Wallet console, create the business and fill in the Business Profile.
2. Open "Google Wallet API" there, note the **Issuer ID**, and add the Gmail addresses of a few test drivers as test accounts
   (a new issuer is in Demo Mode: only these people can save the card until Google grants publishing access).
3. In Google Cloud, create a service account, add its email as a user in the Wallet console, and download its key as a JSON file.
   The key file is a secret: it goes only into the dashboard's upload box, never into chat, email or the repository.
4. Type the Issuer ID and choose the key file in the panel. The server keeps the key sealed with `NUQATI_AUTH_SECRET`
   (`app_settings`, `google_wallet:key`) and never shows it again.
5. When the card looks right on the test phones, press "Request publishing access" in the console (it asks for screenshots).

Android drivers then see "My card in Google Wallet" in the app's Settings. The app asks the server for a signed link and opens it;
Google Wallet shows the card and its Save button. Pressing the button again later sends the new numbers to the saved card (the
server calls Google; if Google cannot be reached the card keeps its old numbers until the next press). The content, the company's
show / hide switches and the QR code are the Apple card's own. The logo is fetched by Google from
`/api/v1/public/wallet/logo.png`, so `NUQATI_PUBLIC_ORIGIN` must be the public HTTPS address. The company's workshop zones are
sent as the card's places; Google decides when to remind the driver near them and words the reminder itself. In the API log:
`GOOGLE_WALLET_NOT_AVAILABLE` (the stored setup cannot be used), `GOOGLE_WALLET_TOKEN_REFUSED` (Google did not accept the key:
check that the service account is a user of the issuer), `GOOGLE_WALLET_NOT_REACHED`.

A wrong setup is written once in the API log as `WALLET_CARD_NOT_AVAILABLE` with what to correct, and the card is then simply not
offered. The `.p12`, its password and `pass.key` are secrets: keep them out of the repository and out of chats. The certificate
lasts one year; renew it under the same Pass Type ID before it ends, or cards stop being made.

## 20. Who the apps are for: client companies' staff only (store listings)

Nuqati is for the staff of the companies that use it (drivers, passengers on company buses, managers), not for the public. There is
**no sign-up** in the apps or on the dashboard: a Super Admin invites a company's administrators, and they add their drivers and staff.
So the store listings should not be public either:

- **Apple:** *Unlisted App Distribution* (the app is reached only through its link, and searching the App Store does not find it), or
  *Custom Apps* through Apple Business Manager (each client company gets the app privately in its own Apple Business Manager). Details
  and the review notes: `docs/IOS.md` section 6.
- **Google Play:** a **private app** for each client's **Managed Google Play** (Play Console, *Advanced settings > Managed Google Play*,
  add the organization ID of each client company). The client's IT team then makes the app available to its people through its Android
  device management. Google does not review private apps for the public store, and they do not show in Play search. If a client has no
  device management, an internal or closed testing track with that company's Google accounts is the alternative.
- **Review notes for both stores:** say that the app is for employees of our client companies and has no sign-up; give a demo company
  and a demo driver login that stay valid (Iqama/ID and password), and a demo company admin e-mail and password for the manager app.
  Do not give that demo driver a temporary password: the app would ask the reviewer to choose a new one.
- **Listing texts, privacy answers and the console steps** for both apps and both stores: `docs/STORE-LISTING.md`.
- **Nuqati Driver on the App Store:** the owner chose a public listing on 22 December 2026 (the app still has no sign-up). The
  listing is filled in by the workflow *App Store listing (check, fill in)*; `docs/STORE-LISTING.md` section 8.

## Road speed data (speeding by the road's own limit)

Companies choose in Configuration whether speeding is also judged by the road's own limit (Off by default, Trial, On); results are on
the Road Speed page. The roads come from OpenStreetMap (© OpenStreetMap contributors), built and loaded once a month by the workflow
`.github/workflows/road-speed-data.yml`. To let it load the data:

1. Make a random key of at least 32 characters (for example `openssl rand -hex 32`).
2. Coolify, the `api` service: add `NUQATI_ROADS_TOKEN` with that key and redeploy.
3. GitHub, repository settings, Secrets and variables, Actions: add the secret `NUQATI_ROADS_TOKEN` with the same key. Optional
   variable `NUQATI_API_ORIGIN` when the dashboard is not at https://nuqati.al-riadah.sa.
4. Actions, "Road speed data", Run workflow (main). The summary says how many road pieces were loaded.

Without the key the routes answer 404 and nothing is checked. Trips are checked in the background, a few a minute, within three days
of their end; a failure is logged as `NUQATI_ROAD_SPEED_CHECK_FAILED` and never touches the trip.

## Dashcam video (Video Gallery and Live Video)

- **Where the videos are.** Files on the Docker volume `nuqati_videos`, mounted in `api` at `/data/videos` (`NUQATI_VIDEO_DIR`): `clips/` for stored videos, `live/` for a live picture while it is watched. The database holds only the list (`vehicle_videos`). A camera service container must mount the same volume at the same path.
- **How much space.** A 30-second clip is roughly 2 to 6 MB per camera. With 15 days kept, 100 vehicles sending 20 event clips a day on two cameras is about 100 to 350 GB. Watch the disk: `docker exec <api-container> du -sh /data/videos`.
- **Clean-up.** About every hour the API deletes videos older than 15 days and files that belong to no row; the log line is `NUQATI_VIDEO_HOUSEKEEPING`. Nothing to schedule.
- **Backups.** The volume is not part of `db_backup`. After a restore of the database from before a video arrived, the file is removed as an orphan within the hour; after losing the volume, the gallery lists videos whose file is gone and playing one answers "no longer on the server" until their 15 days pass.
- **The proxy.** `web/Caddyfile` passes the live picture on without holding it back (`flush_interval -1` on the stream path) and allows the browser to play video from memory (`media-src 'self' blob:`). A different proxy in front must do the same and must not cut a response that lasts 5 minutes.
- **Live video uses the camera's SIM data** (about 4 to 8 MB a minute per camera at the usual sub-stream quality), which is why a viewing ends by itself after 5 minutes.
