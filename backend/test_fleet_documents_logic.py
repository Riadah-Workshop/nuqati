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
    assert r.status(True, TODAY + timedelta(days=30), TODAY) == "expiring"
    assert r.status(True, TODAY + timedelta(days=31), TODAY) == "valid"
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
    assert "vehicle_id=vehicle.id if vehicle else None, driver_id=None if vehicle else d.id" in save
    migration = (APP / "migrations" / "versions" / "0020_documents_cleaning.py").read_text(encoding="utf-8")
    assert "CHECK ((vehicle_id IS NULL) <> (driver_id IS NULL))" in migration
    assert "uq_fleet_documents_vehicle_kind" in migration and "uq_fleet_documents_driver_kind" in migration


def test_only_managers_of_the_company_manage_documents_and_every_statement_names_the_company():
    subject = DOCS[DOCS.index("def _subject("):DOCS.index("@app.get('/api/v1/fleet/documents'")]
    assert "allow(user, *MANAGER_ROLES)" in subject and "scope(user, row.company_id)" in subject
    assert "rules.subject_of(kind) != subject" in subject, "a licence cannot be filed under a vehicle"
    assert "MANAGER_ROLES = ('super_admin', 'company_admin', 'fleet_manager')" in DOCS
    assert DOCS.count("company_id = :c") >= 4
    assert "decode_attachment('invoice'" in DOCS, "pictures are checked, made smaller and stripped of metadata like invoices"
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
