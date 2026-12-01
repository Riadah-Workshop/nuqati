"""Vehicle class (LV light, HV heavy), and removal of the stored live-share links.

One new column, one data clean-up, nothing else is touched.

    vehicles.vehicle_class   'LV' (light vehicle) or 'HV' (heavy vehicle), never empty. Every vehicle that exists today becomes 'LV';
                             a manager changes the heavy ones in the vehicle form. The class decides which event values
                             (speeding limit, harsh braking ...) apply to the vehicle (a later step builds on this column).

    app_settings             the rows with key 'live_share:*' are deleted. The "share a vehicle position by link" feature was removed
                             (docs/compliance/RETENTION_SCHEDULE.md, R10), so nothing reads them any more.
"""
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE vehicles ADD COLUMN vehicle_class character varying(2) DEFAULT 'LV' NOT NULL")
    op.execute("ALTER TABLE vehicles ADD CONSTRAINT vehicles_vehicle_class_check CHECK (vehicle_class IN ('LV','HV'))")
    op.execute("DELETE FROM app_settings WHERE left(key, 11) = 'live_share:'")


def downgrade():
    op.execute("ALTER TABLE vehicles DROP CONSTRAINT vehicles_vehicle_class_check")
    op.execute("ALTER TABLE vehicles DROP COLUMN vehicle_class")
