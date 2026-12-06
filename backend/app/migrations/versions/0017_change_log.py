"""Change log: what changed in the database and who changed it (docs/CHANGE_LOG.md).

A trigger on every table that holds data people enter or decide writes one row to `change_log` per added, changed or removed row,
with the signed-in account (app/change_log.py states it for each transaction) or, when there is none, the database role. The SQL is in
0017_change_log.sql so the same text can be run and read with psql.
"""
from pathlib import Path

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None

SQL = Path(__file__).with_suffix(".sql")


def upgrade():
    # The raw DBAPI cursor sends the script as it is: no parameter parsing, so '%' and ':' in it are harmless (as in 0001).
    cursor = op.get_bind().connection.cursor()
    try:
        cursor.execute(SQL.read_text(encoding="utf-8"))
    finally:
        cursor.close()


def downgrade():
    op.execute("""
        DO $$
        DECLARE t record;
        BEGIN
            FOR t IN SELECT c.relname FROM pg_trigger g JOIN pg_class c ON c.oid = g.tgrelid WHERE g.tgname = 'nuqati_change_log' LOOP
                EXECUTE format('DROP TRIGGER nuqati_change_log ON public.%I', t.relname);
            END LOOP;
        END $$""")
    op.execute("DROP TABLE change_log")
    op.execute("DROP FUNCTION nuqati_change_log_attach()")
    op.execute("DROP FUNCTION nuqati_change_log_excluded()")
    op.execute("DROP FUNCTION nuqati_change_log_row()")
    op.execute("DROP FUNCTION nuqati_change_log_guard()")
    op.execute("DROP FUNCTION nuqati_change_log_value(text, jsonb)")
