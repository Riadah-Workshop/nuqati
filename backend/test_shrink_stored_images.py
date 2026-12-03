"""The one-off command that shrinks pictures stored before uploads were made smaller (app/shrink_stored_images.py)."""
import hashlib
import io

from PIL import Image
from sqlalchemy import create_engine, text

from app.shrink_stored_images import run


def big_jpeg():
    out = io.BytesIO()
    Image.linear_gradient('L').resize((2400, 1800)).convert('RGB').save(out, 'JPEG', quality=95)
    return out.getvalue()


def database():
    engine = create_engine('sqlite://')
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE handover_photos (id INTEGER PRIMARY KEY, mime_type TEXT, sha256 TEXT, data BLOB)"))
        conn.execute(text("CREATE TABLE vehicle_service_attachments (id INTEGER PRIMARY KEY, mime_type TEXT, size_bytes INTEGER, "
                          "sha256 TEXT, data BLOB)"))
        big, pdf = big_jpeg(), b'%PDF-1.4 x %%EOF'
        for i in range(1, 4):
            conn.execute(text("INSERT INTO handover_photos VALUES (:i, 'image/jpeg', :s, :d)"),
                         {'i': i, 's': hashlib.sha256(big).hexdigest(), 'd': big})
        conn.execute(text("INSERT INTO vehicle_service_attachments VALUES (1, 'image/jpeg', :n, 'x', :d)"), {'n': len(big), 'd': big})
        conn.execute(text("INSERT INTO vehicle_service_attachments VALUES (2, 'application/pdf', :n, 'y', :d)"), {'n': len(pdf), 'd': pdf})
    return engine, big, pdf


def test_a_dry_run_changes_nothing():
    engine, big, _ = database()
    totals = run(engine, apply=False, out=lambda _: None)
    assert totals['handover_photos'][0] == 3 and totals['vehicle_service_attachments'][0] == 1
    with engine.connect() as conn:
        assert all(bytes(d) == big for (d,) in conn.execute(text("SELECT data FROM handover_photos")))


def test_apply_shrinks_pictures_keeps_pdfs_and_a_second_run_changes_nothing():
    engine, big, pdf = database()
    run(engine, apply=True, out=lambda _: None)
    with engine.connect() as conn:
        for data, sha in conn.execute(text("SELECT data, sha256 FROM handover_photos")):
            assert len(data) < len(big) and sha == hashlib.sha256(bytes(data)).hexdigest()
            assert max(Image.open(io.BytesIO(bytes(data))).size) == 1280
        size, data = conn.execute(text("SELECT size_bytes, data FROM vehicle_service_attachments WHERE id = 1")).one()
        assert size == len(data) < len(big) and max(Image.open(io.BytesIO(bytes(data))).size) == 1600
        assert bytes(conn.execute(text("SELECT data FROM vehicle_service_attachments WHERE id = 2")).scalar_one()) == pdf
    again = run(engine, apply=True, out=lambda _: None)
    assert all(changed == 0 for changed, _, _ in again.values())
