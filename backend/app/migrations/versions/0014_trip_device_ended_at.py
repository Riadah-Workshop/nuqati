"""Trips that ended on the phone while their points are still uploading: trips.device_ended_at.

Set by POST /api/v1/mobile/trips/{id}/ended. Such a trip stays 'active' until its last point arrives and the phone finishes it
(the distance and the odometer are unchanged), but it no longer holds the car: the driver can hand the vehicle back, and the
upload goes on afterwards, also after the driver signed out.

Nullable, no default: every existing trip keeps NULL, which is what it meant before (a trip that is still being driven).
"""
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE trips ADD COLUMN device_ended_at timestamp with time zone")


def downgrade():
    op.execute("ALTER TABLE trips DROP COLUMN device_ended_at")
