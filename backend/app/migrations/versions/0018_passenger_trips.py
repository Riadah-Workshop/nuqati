"""Passenger trips, and trips the system ends (app/passenger_trips.py).

A driver who rides in someone else's car presses "Passenger" in the app, or a manager marks the trip afterwards. The trip is kept,
with its route, but it is not the vehicle's and not the driver's driving: no odometer, no score, no reports.

    trips.is_passenger        the trip was made as a passenger
    trips.passenger_set_by    who said so last: 'driver', 'manager' (NULL when never set)
    trips.passenger_set_at    when
    trips.last_upload_at      when the server last received anything for the trip (so a trip still uploading is not ended)
    trips.system_ended        the server ended it: active for more than 24 hours and nothing received for an hour
"""
from alembic import op

revision = "0018"
down_revision = "0017"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        ALTER TABLE trips
            ADD COLUMN is_passenger boolean NOT NULL DEFAULT false,
            ADD COLUMN passenger_set_by varchar(16),
            ADD COLUMN passenger_set_at timestamp with time zone,
            ADD COLUMN last_upload_at timestamp with time zone,
            ADD COLUMN system_ended boolean NOT NULL DEFAULT false""")
    op.execute("CREATE INDEX ix_trips_passenger ON trips (company_id, started_at DESC) WHERE is_passenger")


def downgrade():
    op.execute("DROP INDEX ix_trips_passenger")
    op.execute("ALTER TABLE trips DROP COLUMN is_passenger, DROP COLUMN passenger_set_by, DROP COLUMN passenger_set_at, DROP COLUMN last_upload_at, DROP COLUMN system_ended")
