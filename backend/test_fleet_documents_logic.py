"""Vehicle and driver documents, and the daily cleaning photos: the rules (app/fleet_documents_logic.py), and the wiring read from the source."""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from app import fleet_documents_logic as r

APP = Path(__file__).resolve().parent / "app"
DOCS = (APP / "features" / "fleet_documents.py").read_text(encoding="utf-8")
CLEAN = (APP / "features" / "vehicle_cleaning.py").read_text(encoding="utf-8")
TODAY = date(2026, 12, 7)


def test_three_documents_for_a_vehicle_and_two_for_a_driver():
    assert r.VEHICLE_KINDS == ("mvpi", "insurance", "registration") and r.DRIVER_KINDS == ("licence", "iqama")
    assert r.subject_of("mvpi") == "vehicle" and r.subject_of("iqama") == "driver" and r.subject_of("passport") == ""


def test_the_state_of_a_document_follows_its_expiry_day():
    assert r.status(False, None, TODAY) == "missing"
    assert r.status(True, None, TODAY) == "no_date"
    assert r.status(True, TODAY - timedelta(days=1), TODAY) == "expired"
    assert r.status(True, TODAY, TODAY) == "expiring", "the last day is still valid"
    # "expiring" from the company's reminder days (10 unless changed, 18 December 2026)
    assert r.status(True, TODAY + timedelta(days=10), TODAY) == "expiring"
    assert r.status(True, TODAY + timedelta(days=11), TODAY) == "valid"
    assert r.status(True, TODAY + timedelta(days=30), TODAY, 30) == "expiring"
    assert r.days_left(TODAY + timedelta(days=5), TODAY) == 5 and r.days_left(None, TODAY) is None
    assert all(r.needs_attention(s) for s in ("missing", "no_date", "expired", "expiring")) and not r.needs_attention("valid")


def test_an_expiry_day_is_read_and_an_impossible_one_is_refused():
    assert r.clean_expiry("2027-05-31", TODAY) == date(2027, 5, 31)
    assert r.clean_expiry("2025-01-01", TODAY) == date(2025, 1, 1), "an expired document can be recorded"
    assert r.clean_expiry("", TODAY) is None and r.clean_expiry(None, TODAY) is None
    for bad in ("31/05/2027", "soon", "1999-12-31", "2050-01-01"):
        with pytest.raises(r.DocumentError):
            r.clean_expiry(bad, TODAY)


def test_the_day_of_a_cleaning_is_the_riyadh_day():
    assert r.riyadh_day(datetime(2026, 12, 7, 21, 30, tzinfo=timezone.utc)) == date(2026, 12, 8)
    assert r.riyadh_day(datetime(2026, 12, 7, 20, 59, tzinfo=timezone.utc)) == date(2026, 12, 7)
    assert r.riyadh_day(datetime(2026, 12, 7, 22, 0)) == date(2026, 12, 8), "a time without a zone is UTC"


def test_four_photos_a_day_kept_seventy_two_hours():
    assert [r.may_add_cleaning_photo(n) for n in range(6)] == [True, True, True, True, False, False]
    now = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
    assert r.photo_purge_before(now) == now - timedelta(hours=72)


def test_the_cleaning_rate_is_days_cleaned_of_days_driven():
    assert r.cleaning_rate(3, 5) == 60 and r.cleaning_rate(5, 5) == 100 and r.cleaning_rate(0, 4) == 0
    assert r.cleaning_rate(6, 5) == 100, "cleaning on a day without a trip does not go over 100"
    assert r.cleaning_rate(2, 0) is None


def test_a_vehicles_documents_belong_to_the_vehicle_not_to_the_driver():
    own = DOCS[DOCS.index("def _own("):DOCS.index("@app.get('/api/v1/mobile/documents'")]
    assert "Vehicle.assigned_driver_id == d.id" in own, "whoever is linked to the vehicle now"
    save = DOCS[DOCS.index("def driver_save_document("):DOCS.index("@app.get('/api/v1/mobile/documents/{kind}/photo'")]
    assert "vehicle_id=vehicle.id" in save and "if kind != 'mvpi':" in save, "the driver saves only the MVPI himself, on its vehicle"
    migration = (APP / "migrations" / "versions" / "0020_documents_cleaning.py").read_text(encoding="utf-8")
    assert "CHECK ((vehicle_id IS NULL) <> (driver_id IS NULL))" in migration
    assert "uq_fleet_documents_vehicle_kind" in migration and "uq_fleet_documents_driver_kind" in migration


def test_only_managers_of_the_company_manage_documents_and_every_statement_names_the_company():
    subject = DOCS[DOCS.index("def _subject("):DOCS.index("@app.get('/api/v1/fleet/documents'")]
    assert "allow(user, *MANAGER_ROLES)" in subject and "scope(user, row.company_id)" in subject
    assert "rules.subject_of(kind) != subject" in subject, "a licence cannot be filed under a vehicle"
    assert "MANAGER_ROLES = ('super_admin', 'company_admin', 'fleet_manager')" in DOCS
    assert DOCS.count("company_id = :c") >= 4
    scan = (APP / "features" / "document_scan.py").read_text(encoding="utf-8")
    assert "decode_attachment('invoice'" in scan, "pictures are checked, made smaller and stripped of metadata like invoices"
    assert "audit(db, 'document.save'" in DOCS and "audit(db, 'document.delete'" in DOCS


def test_cleaning_is_for_a_driver_with_a_vehicle_once_a_day_and_photos_go_after_72_hours():
    post = CLEAN[CLEAN.index("def driver_cleaning_photo("):CLEAN.index("def purge_cleaning_photos(")]
    assert "own_driving_driver(db, user)" in post and "No vehicle is linked to you" in post
    assert "payload.mime_type not in ('image/jpeg', 'image/png')" in post, "a picture, not a PDF"
    assert ".with_for_update()" in post and "rules.may_add_cleaning_photo(count)" in post
    assert "UNIQUE (driver_id, day)" in (APP / "migrations" / "versions" / "0020_documents_cleaning.py").read_text(encoding="utf-8")
    purge = CLEAN[CLEAN.index("def purge_cleaning_photos("):CLEAN.index("@app.get('/api/v1/fleet/cleaning'")]
    assert "DELETE FROM vehicle_cleaning_photos WHERE created_at < :t" in purge and "rules.photo_purge_before(_now())" in purge
    assert "DELETE FROM vehicle_cleaning " not in purge, "the line that says it was done stays"
    monitor = (APP / "connectivity_alerts.py").read_text(encoding="utf-8")
    assert "from .features.vehicle_cleaning import purge_cleaning_photos" in monitor
    delete = CLEAN[CLEAN.index("def delete_cleaning("):]
    assert "allow(user, *MANAGER_ROLES)" in delete and "scope(user, row['company_id'])" in delete and "audit(db, 'cleaning.delete'" in delete
    photo = CLEAN[CLEAN.index("def fleet_cleaning_photo("):CLEAN.index("@app.delete('/api/v1/fleet/cleaning/{cleaning_id}')")]
    assert "scope(user, row['company_id'])" in photo


# ---- reminders to the driver (December 2026) ----------------------------------------------------------------------------------------

def test_a_driver_is_reminded_on_set_days_and_weekly_once_expired():
    # the company's reminder day (10 unless changed, 18 December 2026), then 7, 3, 1, the day itself, and weekly once expired
    assert [left for left in range(31, -22, -1) if r.reminder_due(left)] == [10, 7, 3, 1, 0, -7, -14, -21]
    assert [left for left in range(31, -1, -1) if r.reminder_due(left, 30)] == [30, 7, 3, 1, 0]
    assert [left for left in range(31, -1, -1) if r.reminder_due(left, 5)] == [5, 3, 1, 0]
    assert r.reminder_due(None) is False, "a document without an expiry day is never reminded"


def test_reminders_go_out_in_the_daytime_in_riyadh():
    from datetime import datetime, timezone
    assert r.reminder_hours(datetime(2026, 12, 7, 6, 0, tzinfo=timezone.utc)) is True       # 09:00 in Riyadh
    assert r.reminder_hours(datetime(2026, 12, 7, 5, 59, tzinfo=timezone.utc)) is False     # 08:59
    assert r.reminder_hours(datetime(2026, 12, 7, 17, 59, tzinfo=timezone.utc)) is True     # 20:59
    assert r.reminder_hours(datetime(2026, 12, 7, 18, 0, tzinfo=timezone.utc)) is False     # 21:00


def test_a_reminder_says_which_document_and_when_in_both_languages():
    from datetime import date
    day = date(2026, 12, 14)
    assert r.reminder_line('licence', 7, day) == ('Driving licence: expires in 7 days (2026-12-14).', 'رخصة القيادة: ينتهي خلال 7 يوماً (2026-12-14).')
    assert r.reminder_line('insurance', 0, day, 'ABC 1200')[0] == 'Vehicle insurance of ABC 1200: expires today.'
    assert r.reminder_line('mvpi', 1, day)[0] == 'Periodic inspection (MVPI): expires tomorrow (2026-12-14).'
    assert r.reminder_line('iqama', -7, day)[0] == 'Iqama / ID: expired on 2026-12-14.'
    body = r.reminder_body([r.reminder_line('licence', 7, day), r.reminder_line('insurance', 0, day, 'ABC 1200')])
    assert body.index('Driving licence') < body.index('My digital documents') < body.index('رخصة القيادة') < body.index('وثائقي الرقمية')
    assert set(r.KIND_WORDS) == set(r.VEHICLE_KINDS) | set(r.DRIVER_KINDS)


def test_the_reminder_job_is_once_a_day_for_each_driver_and_reaches_the_holder_of_the_vehicle():
    job = DOCS.split("def send_document_reminders")[1]
    assert "if not rules.reminder_hours(now):" in job
    assert "driver_id = row['own_driver'] if row['own_driver'] is not None else row['holder']" in job, "a vehicle's document goes to whoever holds the vehicle"
    assert "pg_advisory_xact_lock" in job and "link_kind = :k AND link_id = :d AND created_at >= :s" in job, "one message a day, even with several server processes"
    assert "if driver_id not in reachable[company_id]:" in job, "only an active driver with an app account"
    assert "notify_drivers(told)" in job
    monitor = (APP / "connectivity_alerts.py").read_text(encoding="utf-8")
    assert "send_document_reminders(session)" in monitor and "NUQATI_DOCUMENT_REMINDERS_FAILED" in monitor


def test_a_cleaning_photo_counts_for_the_moment_it_was_taken_while_it_would_still_be_kept():
    """Photos taken with no internet are sent later (the owner, 2026-12-09)."""
    now = datetime(2026, 12, 9, 6, 0, tzinfo=timezone.utc)   # 09:00 in Riyadh
    evening = now - timedelta(hours=14)                       # 19:00 in Riyadh the day before
    assert r.cleaning_taken_at(evening, now) == evening and r.riyadh_day(r.cleaning_taken_at(evening, now)) == date(2026, 12, 8)
    assert r.cleaning_taken_at(evening.replace(tzinfo=None), now) == evening, "a time with no zone is read as UTC"
    # no moment (an app not yet updated), or something that is not a moment: now
    assert r.cleaning_taken_at(None, now) == now and r.cleaning_taken_at("yesterday", now) == now
    # the phone's clock a little ahead is the present; far ahead is not believed
    assert r.cleaning_taken_at(now + timedelta(minutes=4), now) == now
    assert r.cleaning_taken_at(now + timedelta(hours=2), now) == now
    # older than the 72 hours photos are kept: it would be removed at once, so it counts as now
    assert r.cleaning_taken_at(now - timedelta(hours=71, minutes=59), now) == now - timedelta(hours=71, minutes=59)
    assert r.cleaning_taken_at(now - timedelta(hours=72), now) == now
    assert r.cleaning_taken_at(now - timedelta(days=30), now) == now


def test_the_route_uses_the_taken_moment_for_the_day_the_photo_and_a_repeat():
    route = (Path(__file__).resolve().parent / "app" / "features" / "vehicle_cleaning.py").read_text(encoding="utf-8")
    body = route[route.index("def driver_cleaning_photo("):route.index("def purge_cleaning_photos(")]
    assert "taken = rules.cleaning_taken_at(payload.taken_at, _now())" in body and "day = rules.riyadh_day(taken)" in body
    assert "data, created_at) VALUES (:i, :c, :m, :s, :b, :t)" in body, "kept 72 hours from when it was taken"
    assert body.index("_same_photo(db, line_id, taken)") < body.index("rules.may_add_cleaning_photo(count)"), "a repeat is answered before the limit of four"
    assert "taken_at: datetime | None = None" in route, "an app that sends no moment works as before"


# ---- scan only (the owner, 18 December 2026) ---------------------------------------------------------------------------------------

def test_the_driver_scans_each_document_once_and_again_only_when_it_expires_or_his_manager_asks():
    for kind in ("mvpi", "registration", "licence", "iqama"):
        assert r.driver_may_scan(kind, "missing") and r.driver_may_scan(kind, "expired") and r.driver_may_scan(kind, "expiring")
        assert not r.driver_may_scan(kind, "valid"), "scanned once"
        assert not r.driver_may_scan(kind, "no_date"), "a card without a day waits for the manager"
        assert r.driver_may_scan(kind, "valid", rescan_requested=True), "the manager asked"
    assert not any(r.driver_may_scan("insurance", s, True) for s in ("missing", "expired", "valid")), "the insurance is the manager's"


def test_the_reminder_days_are_one_number_for_the_company():
    assert r.DEFAULT_REMINDER_DAYS == 10 and r.clean_reminder_days("14") == 14
    for bad in (0, 61, "soon", None):
        with pytest.raises(r.DocumentError):
            r.clean_reminder_days(bad)


def test_the_driver_cannot_type_a_day_or_keep_a_photo_and_a_photo_is_kept_only_without_a_day():
    put = DOCS[DOCS.index("def driver_save_document("):DOCS.index("@app.get('/api/v1/mobile/documents/{kind}/photo'")]
    assert "raise HTTPException(403, 'Scan this document' if kind in rules.DRIVER_SCANS else 'Your manager adds this document')" in put
    assert "if not scan_allowed(" in put and "raise HTTPException(409, LOCKED[0])" in put
    store = DOCS[DOCS.index("def store_scan("):DOCS.index("def scan_allowed(")]
    assert "keep = photo if expires_on is None else None" in store and "rescan_requested = false" in store
    save = DOCS[DOCS.index("def _save_document("):DOCS.index("def _photo(")]
    assert "Photos of documents are not kept" in save
    assert "if new_day is not None:   # the day is set: the photo kept to read it from goes" in save
    migration = (APP / "migrations" / "versions" / "0038_documents_scan_only.py").read_text(encoding="utf-8")
    assert "WHERE expires_on IS NOT NULL AND data IS NOT NULL" in migration, "photos already kept go, except those still waiting for a day"


def test_a_manager_asks_for_a_new_scan_and_sets_the_reminder_days_and_is_reminded_by_e_mail():
    rescan = DOCS[DOCS.index("def fleet_ask_rescan("):DOCS.index("class DocumentSettingsIn")]
    assert "SET rescan_requested = true" in rescan and "_message_driver(db, cid, holder, rules.RESCAN_TITLE" in rescan
    settings = DOCS[DOCS.index("def fleet_document_settings("):]
    assert "allow(user, *MANAGER_ROLES)" in settings and "UPDATE companies SET document_reminder_days" in settings
    job = DOCS[DOCS.index("def send_document_reminders("):DOCS.index("def send_manager_reminders(")]
    assert "row['kind'] not in rules.DRIVER_SCANS" in job, "the insurance reminder goes to the managers only"
    mail = DOCS[DOCS.index("def send_manager_reminders("):]
    assert "ON CONFLICT DO NOTHING RETURNING company_id" in mail and "role IN ('company_admin', 'fleet_manager')" in mail
