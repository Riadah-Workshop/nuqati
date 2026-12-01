"""Push notifications for the iPhone driver app: one row per phone that asked to be told about new messages.

One new table, nothing else is touched.

    push_devices   the address Apple gave a phone for this app (the "device token"), the driver it belongs to, the language of the
                   app on that phone (the notification text is written in it), and when it was registered and last used.

The token is unique: a phone that is handed to another driver moves to that driver the next time it registers, it never belongs to
two drivers. A row goes away with its driver (ON DELETE CASCADE), when the app signs out, or when Apple says the token is no longer
valid. The token is not a secret that opens anything (only this server, holding the company's Apple key, can use it) but it is
personal data of a device, so it is listed in docs/compliance/DATA_INVENTORY.md.
"""
from alembic import op

revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE push_devices (
            id serial NOT NULL,
            driver_id integer NOT NULL,
            platform character varying(10) DEFAULT 'ios' NOT NULL,
            token character varying(200) NOT NULL,
            language character varying(2) DEFAULT 'en' NOT NULL,
            created_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
            updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
            last_sent_at timestamp with time zone,
            last_error character varying(60),
            CONSTRAINT push_devices_pkey PRIMARY KEY (id),
            CONSTRAINT push_devices_token_key UNIQUE (token),
            CONSTRAINT push_devices_driver_id_fkey FOREIGN KEY (driver_id) REFERENCES drivers (id) ON DELETE CASCADE,
            CONSTRAINT push_devices_platform_check CHECK (platform IN ('ios')),
            CONSTRAINT push_devices_language_check CHECK (language IN ('en', 'ar', 'ur'))
        )""")
    op.execute("CREATE INDEX push_devices_driver_id_idx ON push_devices (driver_id)")


def downgrade():
    op.execute("DROP TABLE push_devices")
