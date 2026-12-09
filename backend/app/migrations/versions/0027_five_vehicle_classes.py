"""Five vehicle classes instead of two (app/vehicle_classes.py).

    vehicles.vehicle_class, company_class_thresholds.vehicle_class
        were 'LV' (light vehicle) or 'HV' (heavy vehicle); now also 'MC' (motorcycle), 'MT' (medium truck) and 'BU' (bus).

Only the two rules that say which codes are allowed are replaced. No row is changed: every vehicle keeps its class, and 'HV' is
now read as "heavy truck". Going back is refused while a vehicle or a class's values use one of the new codes.
"""
from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE vehicles DROP CONSTRAINT vehicles_vehicle_class_check")
    op.execute("ALTER TABLE vehicles ADD CONSTRAINT vehicles_vehicle_class_check CHECK (vehicle_class IN ('MC','LV','MT','HV','BU'))")
    op.execute("ALTER TABLE company_class_thresholds DROP CONSTRAINT company_class_thresholds_class_check")
    op.execute("ALTER TABLE company_class_thresholds ADD CONSTRAINT company_class_thresholds_class_check CHECK (vehicle_class IN ('MC','LV','MT','HV','BU'))")


def downgrade():
    op.execute("ALTER TABLE vehicles DROP CONSTRAINT vehicles_vehicle_class_check")
    op.execute("ALTER TABLE vehicles ADD CONSTRAINT vehicles_vehicle_class_check CHECK (vehicle_class IN ('LV','HV'))")
    op.execute("ALTER TABLE company_class_thresholds DROP CONSTRAINT company_class_thresholds_class_check")
    op.execute("ALTER TABLE company_class_thresholds ADD CONSTRAINT company_class_thresholds_class_check CHECK (vehicle_class IN ('LV','HV'))")
