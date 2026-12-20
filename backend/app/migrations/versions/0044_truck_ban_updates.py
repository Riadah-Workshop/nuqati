"""Keeping the truck ban times up to date (20 December 2026, the owner): reminders and proposals for the Super Admin
(app/truck_ban_watch_logic.py, features/truck_ban_watch.py).

* truck_ban_updates   one row per reminder (before Ramadan, end of a season, each quarter) or per proposal found by the watcher (the
                      rules read from a Muroor announcement, with its link). The key makes each one once only. A proposal is applied or
                      ignored by the Super Admin; nothing is applied by itself.
"""
from alembic import op

revision = "0044"
down_revision = "0043"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""CREATE TABLE truck_ban_updates (
                      id bigserial PRIMARY KEY,
                      kind varchar(12) NOT NULL CHECK (kind IN ('reminder', 'proposal')),
                      dedupe_key varchar(80) NOT NULL UNIQUE,
                      title varchar(300) NOT NULL,
                      body text NOT NULL DEFAULT '',
                      source_url varchar(600),
                      proposed jsonb,
                      status varchar(10) NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'applied', 'ignored', 'done')),
                      decided_by integer REFERENCES users(id) ON DELETE SET NULL,
                      decided_at timestamptz,
                      created_at timestamptz NOT NULL DEFAULT now())""")


def downgrade():
    op.execute("DROP TABLE truck_ban_updates")
