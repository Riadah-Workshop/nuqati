"""Push notifications on Android: the list of phones may now hold Android phones.

No new table. Two changes to push_devices (migration 0011):

    platform   the check allowed 'ios' only; it now allows 'android' too.
    token      widened from 200 to 512 characters. An iPhone's address is 64 hexadecimal characters, an Android phone's registration
               token (Firebase Cloud Messaging) is about 160 letters, digits and : - _ and Google does not promise a length.

Nothing is rewritten: every existing row is an iPhone and stays valid. The downgrade removes the Android rows first (an older
application knows only iPhones).
"""
from alembic import op

revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE push_devices DROP CONSTRAINT push_devices_platform_check")
    op.execute("ALTER TABLE push_devices ADD CONSTRAINT push_devices_platform_check CHECK (platform IN ('ios', 'android'))")
    op.execute("ALTER TABLE push_devices ALTER COLUMN token TYPE character varying(512)")


def downgrade():
    op.execute("DELETE FROM push_devices WHERE platform <> 'ios'")
    op.execute("ALTER TABLE push_devices ALTER COLUMN token TYPE character varying(200)")
    op.execute("ALTER TABLE push_devices DROP CONSTRAINT push_devices_platform_check")
    op.execute("ALTER TABLE push_devices ADD CONSTRAINT push_devices_platform_check CHECK (platform IN ('ios'))")
