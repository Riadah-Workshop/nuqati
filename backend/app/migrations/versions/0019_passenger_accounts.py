"""Passenger accounts: people who ride the company's buses and sign in to the app without driving (app/rider_rules.py).

    drivers.kind                'driver' (as everyone was) or 'passenger'
    vehicles.boarding_code      the code on the bus's sticker (QR and letters); made the first time a manager asks for it
    passenger_attendance        one line per boarding: who, which bus, check-in, check-out, "I arrived safely"
    sos_alerts                  an SOS raised from the app, with the place when the phone had one, and who acknowledged it
"""
from alembic import op

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE drivers ADD COLUMN kind varchar(16) NOT NULL DEFAULT 'driver'")
    op.execute("ALTER TABLE drivers ADD CONSTRAINT drivers_kind_check CHECK (kind IN ('driver','passenger'))")
    op.execute("ALTER TABLE vehicles ADD COLUMN boarding_code varchar(16)")
    op.execute("CREATE UNIQUE INDEX uq_vehicles_boarding_code ON vehicles (boarding_code) WHERE boarding_code IS NOT NULL")
    op.execute("""
        CREATE TABLE passenger_attendance (
            id bigserial PRIMARY KEY,
            company_id integer NOT NULL REFERENCES companies(id),
            driver_id integer NOT NULL REFERENCES drivers(id),
            vehicle_id integer NOT NULL REFERENCES vehicles(id),
            checked_in_at timestamp with time zone NOT NULL DEFAULT now(),
            in_latitude double precision, in_longitude double precision,
            checked_out_at timestamp with time zone,
            out_latitude double precision, out_longitude double precision,
            system_closed boolean NOT NULL DEFAULT false,
            arrived_safe_at timestamp with time zone)""")
    op.execute("CREATE INDEX ix_passenger_attendance_company_time ON passenger_attendance (company_id, checked_in_at DESC)")
    op.execute("CREATE INDEX ix_passenger_attendance_driver_time ON passenger_attendance (driver_id, checked_in_at DESC)")
    op.execute("""
        CREATE TABLE sos_alerts (
            id bigserial PRIMARY KEY,
            company_id integer NOT NULL REFERENCES companies(id),
            driver_id integer NOT NULL REFERENCES drivers(id),
            vehicle_id integer REFERENCES vehicles(id),
            raised_at timestamp with time zone NOT NULL DEFAULT now(),
            latitude double precision, longitude double precision, accuracy_m double precision,
            acknowledged_at timestamp with time zone,
            acknowledged_by integer REFERENCES users(id),
            note varchar(500) NOT NULL DEFAULT '',
            email_sent_at timestamp with time zone)""")
    op.execute("CREATE INDEX ix_sos_alerts_company_time ON sos_alerts (company_id, raised_at DESC)")


def downgrade():
    op.execute("DROP TABLE sos_alerts")
    op.execute("DROP TABLE passenger_attendance")
    op.execute("DROP INDEX uq_vehicles_boarding_code")
    op.execute("ALTER TABLE vehicles DROP COLUMN boarding_code")
    op.execute("ALTER TABLE drivers DROP CONSTRAINT drivers_kind_check")
    op.execute("ALTER TABLE drivers DROP COLUMN kind")
