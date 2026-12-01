"""Manager announcements to drivers: the messages and who received them.

Two new tables, nothing else is touched.

    announcements             one row per message a manager sent. `audience_kind` is 'all', 'sites' or 'drivers'; `audience`
                              keeps the chosen sites or driver ids as JSON for display only. `link_kind`/`link_id` let a
                              message point at something else (a monthly award) without a foreign key to it.
                              `retracted_at` hides a message from the drivers without deleting it.
    announcement_recipients   one row per driver who was in the audience when the message was sent, with the time the
                              phone fetched it (`delivered_at`) and the time the driver opened it (`read_at`).

Both are removed with their company or driver (ON DELETE CASCADE).
"""
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE announcements (
            id serial NOT NULL,
            company_id integer NOT NULL,
            created_by integer,
            category character varying(20) DEFAULT 'announcement' NOT NULL,
            title character varying(160) NOT NULL,
            body text NOT NULL,
            audience_kind character varying(10) NOT NULL,
            audience text DEFAULT '{}' NOT NULL,
            meeting_at timestamp with time zone,
            expires_at timestamp with time zone,
            link_kind character varying(20),
            link_id integer,
            retracted_at timestamp with time zone,
            retracted_by integer,
            created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
            CONSTRAINT announcements_pkey PRIMARY KEY (id),
            CONSTRAINT announcements_company_id_fkey FOREIGN KEY (company_id) REFERENCES companies (id) ON DELETE CASCADE,
            CONSTRAINT announcements_created_by_fkey FOREIGN KEY (created_by) REFERENCES users (id) ON DELETE SET NULL,
            CONSTRAINT announcements_retracted_by_fkey FOREIGN KEY (retracted_by) REFERENCES users (id) ON DELETE SET NULL,
            CONSTRAINT announcements_category_check CHECK (category IN ('announcement', 'advertising', 'meeting', 'recognition', 'other')),
            CONSTRAINT announcements_audience_kind_check CHECK (audience_kind IN ('all', 'sites', 'drivers'))
        )""")
    op.execute("CREATE INDEX idx_announcements_company ON announcements (company_id, id DESC)")
    op.execute("""
        CREATE TABLE announcement_recipients (
            announcement_id integer NOT NULL,
            driver_id integer NOT NULL,
            delivered_at timestamp with time zone,
            read_at timestamp with time zone,
            CONSTRAINT announcement_recipients_pkey PRIMARY KEY (announcement_id, driver_id),
            CONSTRAINT announcement_recipients_announcement_id_fkey FOREIGN KEY (announcement_id) REFERENCES announcements (id) ON DELETE CASCADE,
            CONSTRAINT announcement_recipients_driver_id_fkey FOREIGN KEY (driver_id) REFERENCES drivers (id) ON DELETE CASCADE
        )""")
    op.execute("CREATE INDEX idx_announcement_recipients_driver ON announcement_recipients (driver_id, announcement_id DESC)")


def downgrade():
    # Sent messages and their read times are lost; nothing else depends on these tables.
    op.execute("DROP TABLE announcement_recipients")
    op.execute("DROP TABLE announcements")
