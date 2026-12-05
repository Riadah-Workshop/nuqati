"""Shrink the handover photos and invoice pictures that were stored before app/image_shrink.py existed. Run once, by hand.

    docker compose exec api python -m app.shrink_stored_images            # dry run: counts only, changes nothing
    docker compose exec api python -m app.shrink_stored_images --apply    # shrinks, 50 rows per transaction

Same settings as new uploads (handover: 1280 px, invoices and warranty cards: 1600 px; upright, no metadata). A picture is only
rewritten when the result is smaller, so running it again changes nothing. PDFs are never touched. Take a backup first.

PostgreSQL reuses the freed space for new rows by itself; the database file only gets smaller on disk after `VACUUM FULL` on the
two tables (it locks them while it runs: do it at a quiet hour, see docs/OPERATIONS.md).
"""
from __future__ import annotations

import argparse
import hashlib
import sys

from sqlalchemy import text

from . import image_shrink

TABLES = (
    # table, has size_bytes, max side, quality
    ('handover_photos', False, image_shrink.HANDOVER_MAX_SIDE, image_shrink.HANDOVER_QUALITY),
    ('vehicle_service_attachments', True, image_shrink.DOCUMENT_MAX_SIDE, image_shrink.DOCUMENT_QUALITY),
)
BATCH = 50


def run(connectable, apply: bool, out=print) -> dict[str, tuple[int, int, int]]:
    """Returns {table: (pictures rewritten (or that would be), bytes before, bytes after)}."""
    totals = {}
    for table, has_size, side, quality in TABLES:
        after_id, changed, before_bytes, after_bytes = 0, 0, 0, 0
        while True:
            with connectable.begin() as conn:
                rows = conn.execute(text(f"SELECT id, mime_type, data FROM {table} WHERE id > :after "
                                         f"AND mime_type IN ('image/jpeg', 'image/png') ORDER BY id LIMIT :n"),
                                    {'after': after_id, 'n': BATCH}).all()
                for row in rows:
                    data = bytes(row.data)
                    small = image_shrink.shrink(data, row.mime_type, max_side=side, quality=quality)
                    if len(small.data) >= len(data):
                        continue
                    changed += 1
                    before_bytes += len(data)
                    after_bytes += len(small.data)
                    if apply:
                        sets = "mime_type = :mime, data = :data, sha256 = :sha" + (", size_bytes = :size" if has_size else "")
                        conn.execute(text(f"UPDATE {table} SET {sets} WHERE id = :id"),
                                     {'mime': small.mime_type, 'data': small.data, 'sha': hashlib.sha256(small.data).hexdigest(),
                                      'size': len(small.data), 'id': row.id})
            if not rows:
                break
            after_id = rows[-1].id
        totals[table] = (changed, before_bytes, after_bytes)
        verb = 'shrunk' if apply else 'would shrink'
        out(f"{table}: {verb} {changed} pictures, {before_bytes / 1e6:.1f} MB -> {after_bytes / 1e6:.1f} MB")
    return totals


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--apply', action='store_true', help='rewrite the pictures (without it: counts only)')
    args = parser.parse_args(argv)
    from .db import engine
    run(engine, args.apply)
    if not args.apply:
        print('Dry run: nothing changed. Add --apply to shrink them (take a backup first).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
