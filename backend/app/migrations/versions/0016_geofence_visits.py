"""Geofence visits: how long each vehicle stays inside each geofence (app/geofence_visits.py).

One row per stay: entered at the first GPS point inside the zone, exited at the first point outside it, whichever trip that is
in (a vehicle parked inside overnight is one visit). At most one open visit per vehicle and zone (unique partial index). Rows go
with their company and vehicle (ON DELETE CASCADE); a deleted driver leaves the visit without a driver.
"""
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE geofence_visits (
            id serial PRIMARY KEY,
            company_id integer NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
            vehicle_id integer NOT NULL REFERENCES vehicles(id) ON DELETE CASCADE,
            driver_id integer REFERENCES drivers(id) ON DELETE SET NULL,
            zone_id varchar(64) NOT NULL,
            zone_name varchar(160) NOT NULL,
            entered_at timestamp with time zone NOT NULL,
            exited_at timestamp with time zone,
            entry_trip_id integer,
            exit_trip_id integer,
            started_inside boolean NOT NULL DEFAULT false,
            CONSTRAINT ck_geofence_visit_order CHECK (exited_at IS NULL OR exited_at >= entered_at)
        )""")
    op.execute("CREATE UNIQUE INDEX uq_geofence_visit_open ON geofence_visits (vehicle_id, zone_id) WHERE exited_at IS NULL")
    op.execute("CREATE INDEX ix_geofence_visits_company_time ON geofence_visits (company_id, entered_at DESC)")


def downgrade():
    op.execute("DROP TABLE geofence_visits")
