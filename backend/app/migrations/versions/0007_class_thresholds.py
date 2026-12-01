"""Event values per vehicle class: speeding limit and harsh acceleration / braking for light (LV) and heavy (HV) vehicles.

One new table, nothing else is touched.

    company_class_thresholds   one row per company and vehicle class ('LV' or 'HV') that has its own values: the speeding limit, the
                               harsh acceleration and braking values and the two severe ("aggressive") values, in the same units
                               as company_driving_settings (km/h and m/s2). A class without a row follows the company-wide values in
                               company_driving_settings, so nothing changes for a company until a manager applies values to one class.

The row is removed with its company (ON DELETE CASCADE).
"""
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE company_class_thresholds (
            company_id integer NOT NULL,
            vehicle_class character varying(2) NOT NULL,
            speeding_kmh double precision NOT NULL,
            harsh_accel_ms2 double precision NOT NULL,
            harsh_brake_ms2 double precision NOT NULL,
            aggressive_accel_ms2 double precision NOT NULL,
            aggressive_brake_ms2 double precision NOT NULL,
            updated_at timestamp with time zone DEFAULT CURRENT_TIMESTAMP NOT NULL,
            CONSTRAINT company_class_thresholds_pkey PRIMARY KEY (company_id, vehicle_class),
            CONSTRAINT company_class_thresholds_company_fk FOREIGN KEY (company_id) REFERENCES companies (id) ON DELETE CASCADE,
            CONSTRAINT company_class_thresholds_class_check CHECK (vehicle_class IN ('LV','HV')),
            CONSTRAINT company_class_thresholds_speed_check CHECK (speeding_kmh >= 20 AND speeding_kmh <= 200),
            CONSTRAINT company_class_thresholds_values_check CHECK (
                harsh_accel_ms2 >= 1 AND harsh_accel_ms2 <= 10 AND harsh_brake_ms2 >= 1 AND harsh_brake_ms2 <= 10
                AND aggressive_accel_ms2 > harsh_accel_ms2 AND aggressive_accel_ms2 <= 20
                AND aggressive_brake_ms2 > harsh_brake_ms2 AND aggressive_brake_ms2 <= 20)
        )""")


def downgrade():
    op.execute("DROP TABLE company_class_thresholds")
